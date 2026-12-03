from __future__ import annotations

import sys
import time

sys.path.insert(0, ".")

from PyQt5.QtCore import QCoreApplication, QTimer

from imageview.single_instance import SingleInstanceServer

app = QCoreApplication([])
server = SingleInstanceServer(app)


def got(args):
    print("GOT", args, flush=True)


server.arguments_received.connect(got)
print("LISTEN", server.listen(), flush=True)
QTimer.singleShot(8000, app.quit)
app.exec_()
print("DONE", flush=True)
