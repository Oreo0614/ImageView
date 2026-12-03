import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from imageview.xmp import read_rating, sidecar_for, write_rating

d = tempfile.mkdtemp()
p = os.path.join(d, "IMG_1.JPG")
shutil.copy2("tests/demo/DSC_2041.JPG", p)
write_rating(p, 3, "pick")
print(open(sidecar_for(p), encoding="utf-8").read())
side = sidecar_for(p)
existing = """<?xpacket begin="\ufeff"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/"
    xmlns:dc="http://purl.org/dc/elements/1.1/" xmp:Rating="1" xmp:Label="Keep"
    dc:title="Test"/>
 </rdf:RDF>
</x:xmpmeta>"""
open(side, "w", encoding="utf-8").write(existing)
write_rating(p, 5, "reject")
print("--- patched ---")
print(open(side, encoding="utf-8").read())
print(read_rating(p))
shutil.rmtree(d, ignore_errors=True)
