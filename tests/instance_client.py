from __future__ import annotations

import sys

sys.path.insert(0, ".")

from imageview.single_instance import send_to_existing

print("SEND", send_to_existing([r"C:\tmp\a.jpg", r"C:\tmp\b.arw"]), flush=True)
