import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetch_native_product import baseline_from, nodes  # noqa: E402


def test_nodes_quote_each_part():
    assert nodes("A.SAFE", "GRANULE", "x y") == "/Nodes(A.SAFE)/Nodes(GRANULE)/Nodes(x%20y)"


def test_baseline_read_from_product_metadata(tmp_path):
    xml = tmp_path / "MTD_MSIL2A.xml"
    xml.write_text('<?xml version="1.0"?><n1:Level-2A_User_Product xmlns:n1="urn:x"><General_Info><Product_Info>'
                   "<PROCESSING_BASELINE>05.10</PROCESSING_BASELINE></Product_Info></General_Info>"
                   "</n1:Level-2A_User_Product>")
    assert baseline_from(xml) == "05.10"
