import os
import json
from io import StringIO

import pandas as pd
import geopandas as gpd
import plotly.express as px
from flask import Flask, render_template, request, Response, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from shapely.geometry import box

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret-key")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://root:@127.0.0.1:3306/property_spatial_db?charset=utf8mb4"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)


class Property(db.Model):
    __tablename__ = "properties"
    id = db.Column(db.Integer, primary_key=True)
    property_code = db.Column(db.String(20), unique=True, nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    price = db.Column(db.BigInteger, nullable=False)
    land_area = db.Column(db.Float, nullable=False)
    building_area = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(30), nullable=False)
    bedrooms = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


# Batas wilayah ilustratif untuk data dummy di area Jakarta.
# Ini BUKAN batas administrasi resmi dan hanya untuk demonstrasi spatial join.
WEST, EAST = 106.65, 106.95
SOUTH, NORTH = -6.35, -6.10
ZONE_NAMES = [
    "Zona Barat Laut", "Zona Tengah Laut", "Zona Timur Laut",
    "Zona Barat Selatan", "Zona Tengah Selatan", "Zona Timur Selatan"
]


def make_zones():
    """Membuat 6 poligon grid dummy dalam CRS WGS84 (EPSG:4326)."""
    lon_edges = [WEST, 106.75, 106.85, EAST]
    lat_edges = [SOUTH, -6.225, NORTH]
    rows = []
    names = iter(ZONE_NAMES)
    for row in range(2):
        for col in range(3):
            rows.append({
                "zone": next(names),
                "geometry": box(lon_edges[col], lat_edges[row],
                                lon_edges[col + 1], lat_edges[row + 1])
            })
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def seed_database():
    """Mengisi tepat 2.000 observasi dummy jika tabel masih kosong."""
    import numpy as np
    if Property.query.first():
        return
    rng = np.random.default_rng(2026)
    categories = np.array(["Rumah", "Apartemen", "Tanah", "Ruko"])
    weights = [0.55, 0.20, 0.15, 0.10]
    batch = []
    for i in range(2000):
        category = str(rng.choice(categories, p=weights))
        lat = float(rng.uniform(SOUTH + 0.002, NORTH - 0.002))
        lon = float(rng.uniform(WEST + 0.002, EAST - 0.002))
        if category == "Rumah":
            land = float(rng.uniform(60, 350))
            building = float(land * rng.uniform(0.55, 1.35))
            base_per_m2 = rng.uniform(7_000_000, 17_000_000)
        elif category == "Apartemen":
            land = float(rng.uniform(20, 120))  # luas unit sebagai denominator konsisten
            building = land
            base_per_m2 = rng.uniform(10_000_000, 25_000_000)
        elif category == "Tanah":
            land = float(rng.uniform(70, 600))
            building = 0.0
            base_per_m2 = rng.uniform(5_000_000, 13_000_000)
        else:
            land = float(rng.uniform(50, 250))
            building = float(land * rng.uniform(0.7, 1.5))
            base_per_m2 = rng.uniform(8_000_000, 20_000_000)
        # Variasi spasial sederhana: lokasi lebih ke timur/utara sedikit lebih mahal.
        location_factor = 0.85 + (lon - WEST) / (EAST - WEST) * 0.25
        location_factor += (lat - SOUTH) / (NORTH - SOUTH) * 0.08
        price = int(max(land * base_per_m2 * location_factor * rng.lognormal(0, 0.22), 50_000_000))
        batch.append(Property(
            property_code=f"PRP-{i+1:04d}", latitude=lat, longitude=lon,
            price=price, land_area=round(land, 2),
            building_area=round(building, 2), category=category,
            bedrooms=int(rng.integers(0, 6))
        ))
    db.session.bulk_save_objects(batch)
    db.session.commit()


def get_analysis_frame():
    records = Property.query.order_by(Property.id).all()
    df = pd.DataFrame([{
        "id": x.id, "kode": x.property_code, "latitude": x.latitude,
        "longitude": x.longitude, "harga": x.price,
        "luas_tanah": x.land_area, "luas_bangunan": x.building_area,
        "kategori": x.category, "kamar_tidur": x.bedrooms
    } for x in records])
    if df.empty:
        return df, make_zones()

    # Pembersihan dasar: nilai kosong/tidak valid dibuang, luas harus positif.
    df = df.dropna(subset=["latitude", "longitude", "harga", "luas_tanah",
                           "luas_bangunan", "kategori"])
    df = df[(df["harga"] > 0) & (df["luas_tanah"] > 0) &
            (df["luas_bangunan"] >= 0)]
    df = df[df["latitude"].between(-90, 90) & df["longitude"].between(-180, 180)]

    # Denominator konsisten: harga per m² selalu memakai LUAS TANAH.
    # Untuk apartemen, field luas_tanah merepresentasikan luas unit.
    df["harga_per_m2"] = df["harga"] / df["luas_tanah"]

    # GeoPandas: titik dan poligon sama-sama EPSG:4326 sebelum spatial join.
    points = gpd.GeoDataFrame(
        df.copy(),
        geometry=gpd.points_from_xy(df["longitude"], df["latitude"]),
        crs="EPSG:4326"
    )
    zones = make_zones()
    joined = gpd.sjoin(points, zones, how="left", predicate="within")
    joined = joined.drop(columns=["index_right"], errors="ignore")
    joined["zone"] = joined["zone"].fillna("Di luar zona")
    return joined, zones


def rupiah(value):
    return "Rp " + f"{value:,.0f}".replace(",", ".")


def make_charts(df, zones):
    if df.empty:
        return {key: "<p>Belum ada data untuk ditampilkan.</p>" for key in
                ["map", "choropleth", "scatter", "box", "histogram"]}

    # 1. Scatter map: titik lokasi, ukuran/warna berdasarkan harga.
    f1 = px.scatter_map(
        df, lat="latitude", lon="longitude", color="harga",
        size="harga", size_max=13, hover_name="kode",
        hover_data={"kategori": True, "harga": ":,.0f",
                    "luas_tanah": True, "harga_per_m2": ":,.0f",
                    "latitude": False, "longitude": False},
        zoom=10, height=480, map_style="open-street-map",
        title="Persebaran Lokasi dan Harga Properti"
    )

    # 2. Choropleth map: median harga per zona hasil spatial join.
    summary = df.groupby("zone", as_index=False)["harga"].median()
    summary = summary.rename(columns={"harga": "median_harga"})
    zone_map = zones.merge(summary, on="zone", how="left")
    zone_map["median_harga"] = zone_map["median_harga"].fillna(0)
    f2 = px.choropleth_map(
        zone_map, geojson=json.loads(zone_map.to_json()),
        locations="zone", featureidkey="properties.zone",
        color="median_harga", hover_name="zone",
        hover_data={"median_harga": ":,.0f"},
        center={"lat": -6.225, "lon": 106.80}, zoom=10,
        map_style="open-street-map", height=480,
        title="Median Harga Properti per Zona"
    )

    # 3. Scatter: hubungan luas tanah dengan harga.
    f3 = px.scatter(
        df, x="luas_tanah", y="harga", color="kategori",
        hover_name="kode", hover_data=["zone", "harga_per_m2"],
        labels={"luas_tanah": "Luas tanah/unit (m²)", "harga": "Harga (Rp)"},
        title="Hubungan Luas Tanah/Unit dengan Harga"
    )

    # 4. Box plot: variasi harga per kategori.
    f4 = px.box(
        df, x="kategori", y="harga", color="kategori", points="outliers",
        labels={"kategori": "Kategori", "harga": "Harga (Rp)"},
        title="Distribusi Harga Berdasarkan Kategori"
    )

    # 5. Histogram: distribusi harga.
    f5 = px.histogram(
        df, x="harga", color="kategori", nbins=35, barmode="overlay",
        opacity=0.72, labels={"harga": "Harga (Rp)", "count": "Jumlah properti"},
        title="Histogram Distribusi Harga Properti"
    )
    figs = [f1, f2, f3, f4, f5]
    return {
        key: fig.to_html(full_html=False, include_plotlyjs=False,
                         config={"responsive": True, "displaylogo": False})
        for key, fig in zip(["map", "choropleth", "scatter", "box", "histogram"], figs)
    }


@app.route("/")
def dashboard():
    if not Property.query.first():
        flash("Database belum berisi data. Klik tombol Inisialisasi Data Dummy.", "info")
    df, zones = get_analysis_frame()
    categories = sorted(df["kategori"].dropna().unique().tolist()) if not df.empty else []
    zone_options = sorted(df["zone"].dropna().unique().tolist()) if not df.empty else []

    selected_category = request.args.get("kategori", "Semua")
    selected_zone = request.args.get("zona", "Semua")
    min_price = request.args.get("min_harga", "")
    max_price = request.args.get("max_harga", "")

    filtered = df.copy()
    if selected_category != "Semua":
        filtered = filtered[filtered["kategori"] == selected_category]
    if selected_zone != "Semua":
        filtered = filtered[filtered["zone"] == selected_zone]
    try:
        if min_price:
            filtered = filtered[filtered["harga"] >= float(min_price)]
        if max_price:
            filtered = filtered[filtered["harga"] <= float(max_price)]
    except ValueError:
        flash("Filter harga harus berupa angka.", "warning")

    kpi = {
        "count": int(len(filtered)),
        "median_price": rupiah(filtered["harga"].median()) if len(filtered) else "Rp 0",
        "median_m2": rupiah(filtered["harga_per_m2"].median()) if len(filtered) else "Rp 0"
    }
    charts = make_charts(filtered, zones)
    return render_template(
        "index.html", charts=charts, kpi=kpi, categories=categories,
        zones=zone_options, selected_category=selected_category,
        selected_zone=selected_zone, min_price=min_price, max_price=max_price
    )


@app.route("/init-db", methods=["POST"])
def init_db():
    try:
        db.create_all()
        seed_database()
        flash("Database siap. Data dummy berjumlah 2.000 observasi (jika tabel sebelumnya kosong).", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Gagal menyiapkan database: {exc}", "danger")
    return redirect(url_for("dashboard"))


def filtered_data():
    df, _ = get_analysis_frame()
    category = request.args.get("kategori", "Semua")
    zone = request.args.get("zona", "Semua")
    if category != "Semua":
        df = df[df["kategori"] == category]
    if zone != "Semua":
        df = df[df["zone"] == zone]
    return df


@app.route("/export/csv")
def export_csv():
    df = filtered_data()
    cols = ["kode", "latitude", "longitude", "harga", "luas_tanah",
            "luas_bangunan", "kategori", "kamar_tidur", "zone", "harga_per_m2"]
    output = df[cols].to_csv(index=False)
    return Response(output, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=property_analysis.csv"})


@app.route("/export/geojson")
def export_geojson():
    df = filtered_data()
    gdf = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(df["longitude"], df["latitude"]),
        crs="EPSG:4326"
    )
    return Response(gdf.to_json(), mimetype="application/geo+json",
                    headers={"Content-Disposition": "attachment; filename=property_points.geojson"})


@app.route("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}, 500


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
