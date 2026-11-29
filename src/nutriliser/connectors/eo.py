"""Earth-observation adapters built on open standards. Optional dependencies."""
from __future__ import annotations


class StacEOSource:
    """Scene discovery through any STAC API (e.g. a Sentinel-2 L2A catalogue)."""

    def __init__(self, url: str, collection: str = "sentinel-2-l2a"):
        from pystac_client import Client  # pip install nutriliser[stac]
        self.client = Client.open(url)
        self.collection = collection

    def items(self, bbox: list[float], datetime_range: str, max_cloud: int = 20):
        search = self.client.search(collections=[self.collection], bbox=bbox, datetime=datetime_range,
                                    query={"eo:cloud_cover": {"lt": max_cloud}})
        return list(search.items())


class DataCubeSource:
    """Analysis-ready layers through an Open Data Cube instance (dc.load)."""

    def __init__(self, app: str = "nutriliser"):
        import datacube  # pip install nutriliser[datacube]
        self.dc = datacube.Datacube(app=app)

    def load(self, product: str, x: tuple, y: tuple, time: tuple, measurements: list[str]):
        return self.dc.load(product=product, x=x, y=y, time=time, measurements=measurements)
