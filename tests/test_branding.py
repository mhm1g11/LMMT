import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
from contextlib import ExitStack
import unittest
from importlib.resources import files
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication
from lmmt.branding import (APP_NAME, APP_DISPLAY_NAME, APP_VERSION, WINDOW_TITLE,
                           ASSET_SIZES, app_icon, configure_application)
from lmmt.editing.assets import SignatureStore
from lmmt.ui.window import MainWindow


class BrandingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_application_metadata_window_and_high_dpi_icon(self):
        original = (self.app.applicationName(),self.app.applicationDisplayName(),
                    self.app.applicationVersion(),self.app.windowIcon())
        self.addCleanup(lambda:self.app.setApplicationName(original[0]))
        self.addCleanup(lambda:self.app.setApplicationDisplayName(original[1]))
        self.addCleanup(lambda:self.app.setApplicationVersion(original[2]))
        self.addCleanup(lambda:self.app.setWindowIcon(original[3]))
        configure_application(self.app)
        self.assertEqual(self.app.applicationName(),"LMPT!")
        self.assertEqual(self.app.applicationDisplayName(),"Let Me PDF This!")
        self.assertEqual(self.app.applicationVersion(),APP_VERSION)
        self.assertFalse(self.app.windowIcon().isNull())
        self.assertEqual({size.width() for size in app_icon().availableSizes()},set(ASSET_SIZES))
        bitmap = app_icon().pixmap(QSize(32,32),2.0)
        self.assertEqual(bitmap.size(),QSize(64,64))
        self.assertEqual(bitmap.devicePixelRatio(),2)
        window = MainWindow()
        self.assertEqual(window.windowTitle(),WINDOW_TITLE)
        self.assertFalse(window.windowIcon().isNull())
        # No worker was started, so finish the owned workspace synchronously.
        window.workspace.close()
        window.cleaned = True
        window.close()

    def test_packaged_png_and_ico_sizes_and_real_transparency(self):
        root = files("lmmt.ui").joinpath("assets")
        for name,size in [("logo.png",1024)]+[(f"icon-{n}.png",n) for n in ASSET_SIZES]:
            with self.subTest(asset=name),root.joinpath(name).open("rb") as stream,Image.open(stream) as image:
                self.assertEqual(image.size,(size,size))
                self.assertEqual(image.mode,"RGBA")
                self.assertEqual(image.getextrema()[3],(0,255))
                self.assertEqual(image.getpixel((0,0))[3],0)
                self.assertGreaterEqual(image.getpixel((size//2,size//2))[3],250)
        with root.joinpath("app.ico").open("rb") as stream,Image.open(stream) as image:
            self.assertEqual(image.ico.sizes(),{(n,n) for n in ASSET_SIZES if n <= 256})
            for size in image.ico.sizes():
                # Pillow PNG-backed ICO frames share the container stream.
                with root.joinpath("app.ico").open("rb") as frame_stream,Image.open(frame_stream) as container:
                    frame = container.ico.getimage(size)
                    self.assertEqual(frame.mode,"RGBA")
                    self.assertEqual(frame.getpixel((0,0))[3],0)
                    frame.close()

    def test_signature_rename_keeps_existing_library_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            environment = {"LOCALAPPDATA":directory,"HOME":str(root/"home"),"USERPROFILE":str(root/"home")}
            stack = ExitStack()
            self.addCleanup(stack.close)
            stack.enter_context(patch.dict(os.environ,environment))
            stack.enter_context(patch("lmmt.editing.assets.data_location",return_value=root/"data"))
            image = root/"signature.png"
            Image.new("RGBA",(40,20),(10,20,30,180)).save(image)
            legacy = SignatureStore(root/"LMMT"/"signatures")
            old = legacy.add(image)
            before = old.read_bytes()
            store = SignatureStore()
            self.assertEqual(store.root,root/"data"/"LMPT"/"signatures")
            self.assertEqual(store.list(),[old])
            new = store.add(image)
            self.assertEqual(store.list(),[new])
            self.assertEqual(new.parent,store.root)
            self.assertEqual(old.read_bytes(),before)
            self.assertEqual(SignatureStore(root/"isolated").list(),[])
