from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from pypdf import PdfReader, PdfWriter

try:
    from PIL import Image
except ImportError:
    Image = None

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = Path(__file__).parent

    return str(Path(base_path) / relative_path)


APP_TITLE = "Let Me Merge This!"

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".doc", ".docx", ".docm", ".rtf", ".odt",
    ".xls", ".xlsx", ".xlsm", ".xlsb", ".ods",
    ".ppt", ".pptx", ".pptm", ".odp",
    ".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff",
}

WORD_EXTENSIONS = {
    ".doc", ".docx", ".docm", ".rtf", ".odt"
}

EXCEL_EXTENSIONS = {
    ".xls", ".xlsx", ".xlsm", ".xlsb", ".ods"
}

POWERPOINT_EXTENSIONS = {
    ".ppt", ".pptx", ".pptm", ".odp"
}

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"
}


# ============================================================
# PDF CONVERSION
# ============================================================

def unique_pdf_path(output_dir: Path, source: Path, index: int) -> Path:
    """
    Creates a unique temporary PDF filename.
    """

    safe_name = "".join(
        c if c.isalnum() or c in "._-" else "_"
        for c in source.stem
    )

    return output_dir / f"{index:03d}_{safe_name}.pdf"


# ============================================================
# LIBREOFFICE FALLBACK
# ============================================================

def find_libreoffice() -> str | None:
    """
    Try to find LibreOffice on the computer.
    """

    candidates = [
        shutil.which("soffice"),
        shutil.which("libreoffice"),
    ]

    if os.name == "nt":
        candidates += [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ]

    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return str(candidate)

    return None


def convert_with_libreoffice(
    source: Path,
    target_pdf: Path
) -> None:

    soffice = find_libreoffice()

    if not soffice:
        raise RuntimeError(
            "LibreOffice is not installed or could not be found. "
            "Install Microsoft Office or LibreOffice to convert Office documents."
        )

    with tempfile.TemporaryDirectory(
        prefix="docmerge_lo_"
    ) as lo_dir:

        lo_dir_path = Path(lo_dir)

        cmd = [
            soffice,
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(lo_dir_path),
            str(source),
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180,
        )

        produced = lo_dir_path / f"{source.stem}.pdf"

        if result.returncode != 0 or not produced.exists():

            detail = (
                result.stderr
                or result.stdout
                or "Unknown LibreOffice conversion error"
            ).strip()

            raise RuntimeError(
                f"LibreOffice could not convert "
                f"{source.name}: {detail}"
            )

        shutil.move(
            str(produced),
            str(target_pdf),
        )


# ============================================================
# MICROSOFT OFFICE CONVERSION
# ============================================================

def _import_win32com():

    try:
        import pythoncom
        import win32com.client

        return pythoncom, win32com.client

    except ImportError as exc:

        raise RuntimeError(
            "Microsoft Office conversion support requires "
            "the 'pywin32' Python package."
        ) from exc


def convert_word_with_office(
    source: Path,
    target_pdf: Path
) -> None:

    pythoncom, win32 = _import_win32com()

    pythoncom.CoInitialize()

    word = None
    doc = None

    try:

        word = win32.DispatchEx(
            "Word.Application"
        )

        word.Visible = False
        word.DisplayAlerts = 0

        doc = word.Documents.Open(
            str(source.resolve()),
            ReadOnly=True,
        )

        # 17 = Word PDF export format
        doc.ExportAsFixedFormat(
            str(target_pdf.resolve()),
            17,
        )

    finally:

        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass

        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass

        pythoncom.CoUninitialize()


def convert_excel_with_office(
    source: Path,
    target_pdf: Path
) -> None:

    pythoncom, win32 = _import_win32com()

    pythoncom.CoInitialize()

    excel = None
    workbook = None

    try:

        excel = win32.DispatchEx(
            "Excel.Application"
        )

        excel.Visible = False
        excel.DisplayAlerts = False

        workbook = excel.Workbooks.Open(
            str(source.resolve()),
            ReadOnly=True,
        )

        # 0 = Excel PDF export format
        workbook.ExportAsFixedFormat(
            0,
            str(target_pdf.resolve()),
        )

    finally:

        if workbook is not None:
            try:
                workbook.Close(False)
            except Exception:
                pass

        if excel is not None:
            try:
                excel.Quit()
            except Exception:
                pass

        pythoncom.CoUninitialize()


def convert_powerpoint_with_office(
    source: Path,
    target_pdf: Path
) -> None:

    pythoncom, win32 = _import_win32com()

    pythoncom.CoInitialize()

    powerpoint = None
    presentation = None

    try:

        powerpoint = win32.DispatchEx(
            "PowerPoint.Application"
        )

        presentation = (
            powerpoint.Presentations.Open(
                str(source.resolve()),
                ReadOnly=True,
                Untitled=False,
                WithWindow=False,
            )
        )

        # 32 = PowerPoint PDF format
        presentation.SaveAs(
            str(target_pdf.resolve()),
            32,
        )

    finally:

        if presentation is not None:
            try:
                presentation.Close()
            except Exception:
                pass

        if powerpoint is not None:
            try:
                powerpoint.Quit()
            except Exception:
                pass

        pythoncom.CoUninitialize()


# ============================================================
# IMAGE CONVERSION
# ============================================================

def convert_image(
    source: Path,
    target_pdf: Path
) -> None:

    if Image is None:

        raise RuntimeError(
            "Image conversion requires Pillow.\n\n"
            "Install it with:\n"
            "pip install Pillow"
        )

    with Image.open(source) as img:

        # Images with transparency need a white background.
        if (
            img.mode in ("RGBA", "LA")
            or (
                img.mode == "P"
                and "transparency" in img.info
            )
        ):

            rgba = img.convert("RGBA")

            background = Image.new(
                "RGB",
                rgba.size,
                "white",
            )

            background.paste(
                rgba,
                mask=rgba.getchannel("A"),
            )

            final = background

        else:

            final = img.convert("RGB")

        final.save(
            target_pdf,
            "PDF",
            resolution=150.0,
        )


# ============================================================
# GENERAL CONVERSION FUNCTION
# ============================================================

def convert_to_pdf(
    source: Path,
    target_pdf: Path
) -> None:

    ext = source.suffix.lower()

    # Existing PDFs do not need conversion.
    if ext == ".pdf":

        shutil.copy2(
            source,
            target_pdf,
        )

        return

    # Images
    if ext in IMAGE_EXTENSIONS:

        convert_image(
            source,
            target_pdf,
        )

        return

    # Office documents
    if ext in (
        WORD_EXTENSIONS
        | EXCEL_EXTENSIONS
        | POWERPOINT_EXTENSIONS
    ):

        office_error = None

        # On Windows, try Microsoft Office first.
        if os.name == "nt":

            try:

                if ext in WORD_EXTENSIONS:

                    convert_word_with_office(
                        source,
                        target_pdf,
                    )

                elif ext in EXCEL_EXTENSIONS:

                    convert_excel_with_office(
                        source,
                        target_pdf,
                    )

                else:

                    convert_powerpoint_with_office(
                        source,
                        target_pdf,
                    )

                return

            except Exception as exc:

                office_error = exc

        # If Microsoft Office fails,
        # try LibreOffice.
        try:

            convert_with_libreoffice(
                source,
                target_pdf,
            )

            return

        except Exception as lo_exc:

            if office_error is not None:

                raise RuntimeError(
                    f"Could not convert {source.name}.\n\n"
                    f"Microsoft Office error:\n"
                    f"{office_error}\n\n"
                    f"LibreOffice error:\n"
                    f"{lo_exc}"
                ) from lo_exc

            raise

    raise RuntimeError(
        f"Unsupported file type: "
        f"{source.suffix or '(no extension)'}"
    )


# ============================================================
# PDF MERGING
# ============================================================

def merge_pdfs(
    pdf_paths: list[Path],
    output_path: Path
) -> int:

    writer = PdfWriter()

    page_count = 0

    try:

        for pdf in pdf_paths:

            reader = PdfReader(
                str(pdf)
            )

            if reader.is_encrypted:

                try:
                    reader.decrypt("")

                except Exception as exc:

                    raise RuntimeError(
                        "Password-protected PDF "
                        f"cannot be merged: {pdf.name}"
                    ) from exc

            for page in reader.pages:

                writer.add_page(page)

                page_count += 1

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with output_path.open("wb") as handle:

            writer.write(handle)

    finally:

        writer.close()

    return page_count


# ============================================================
# USER INTERFACE
# ============================================================

class MergeDocumentsApp(tk.Tk):

    def __init__(self) -> None:

        super().__init__()

        self.icon_image = tk.PhotoImage(
            file=resource_path("logo.png")
        )

        self.iconphoto(
            True,
            self.icon_image
        )

        self.title(APP_TITLE)

        
        self.geometry("850x560")

        self.minsize(
            700,
            450,
        )

        self.files: list[Path] = []

        self._drag_item = None

        self._busy = False

        self._build_ui()

        self._bind_shortcuts()


    # --------------------------------------------------------
    # BUILD WINDOW
    # --------------------------------------------------------

    def _build_ui(self) -> None:

        outer = ttk.Frame(
            self,
            padding=12,
        )

        outer.pack(
            fill="both",
            expand=True,
        )


        title = ttk.Label(
            outer,
            text="Let me merge these documents for you!",
            font=(
                "Segoe UI",
                15,
                "bold",
            ),
        )

        title.pack(
            anchor="w",
        )


        subtitle = ttk.Label(
            outer,
            text=(
                "Add PDFs, Office documents or images. "
                "Arrange them in the desired order, "
                "create one PDF. "
                "And delete Adobe Acrobat from your computer."
            ),
        )

        subtitle.pack(
            anchor="w",
            pady=(2, 10),
        )


        # ====================================================
        # TOOLBAR
        # ====================================================

        toolbar = ttk.Frame(outer)

        toolbar.pack(
            fill="x",
            pady=(0, 8),
        )


        self.add_button = ttk.Button(
            toolbar,
            text="Add files...",
            command=self.add_files,
        )

        self.add_button.pack(
            side="left",
        )


        ttk.Button(
            toolbar,
            text="Remove",
            command=self.remove_selected,
        ).pack(
            side="left",
            padx=(6, 0),
        )


        ttk.Button(
            toolbar,
            text="Move up",
            command=lambda: self.move_selected(-1),
        ).pack(
            side="left",
            padx=(14, 0),
        )


        ttk.Button(
            toolbar,
            text="Move down",
            command=lambda: self.move_selected(1),
        ).pack(
            side="left",
            padx=(6, 0),
        )


        ttk.Button(
            toolbar,
            text="Clear",
            command=self.clear_files,
        ).pack(
            side="right",
        )


        # ====================================================
        # FILE LIST
        # ====================================================

        tree_frame = ttk.Frame(outer)

        tree_frame.pack(
            fill="both",
            expand=True,
        )


        self.tree = ttk.Treeview(
            tree_frame,
            columns=(
                "order",
                "name",
                "type",
                "folder",
            ),
            show="headings",
            selectmode="extended",
        )


        self.tree.heading(
            "order",
            text="#",
        )

        self.tree.heading(
            "name",
            text="File",
        )

        self.tree.heading(
            "type",
            text="Type",
        )

        self.tree.heading(
            "folder",
            text="Folder",
        )


        self.tree.column(
            "order",
            width=45,
            anchor="center",
            stretch=False,
        )

        self.tree.column(
            "name",
            width=280,
        )

        self.tree.column(
            "type",
            width=90,
            anchor="center",
            stretch=False,
        )

        self.tree.column(
            "folder",
            width=360,
        )


        self.tree.pack(
            side="left",
            fill="both",
            expand=True,
        )


        scrollbar = ttk.Scrollbar(
            tree_frame,
            orient="vertical",
            command=self.tree.yview,
        )

        scrollbar.pack(
            side="right",
            fill="y",
        )


        self.tree.configure(
            yscrollcommand=scrollbar.set
        )


        # Drag rows to reorder
        self.tree.bind(
            "<ButtonPress-1>",
            self._drag_start,
        )

        self.tree.bind(
            "<B1-Motion>",
            self._drag_motion,
        )

        self.tree.bind(
            "<ButtonRelease-1>",
            self._drag_end,
        )


        note = ttk.Label(
            outer,
            text=(
                "Tip: drag rows up and down "
                "to change the merge order."
            ),
        )

        note.pack(
            anchor="w",
            pady=(7, 10),
        )


        # ====================================================
        # BOTTOM STATUS BAR
        # ====================================================

        bottom = ttk.Frame(outer)

        bottom.pack(
            fill="x",
        )


        self.status_var = tk.StringVar(
            value="Ready"
        )


        self.status = ttk.Label(
            bottom,
            textvariable=self.status_var,
        )

        self.status.pack(
            side="left",
            fill="x",
            expand=True,
        )


        self.progress = ttk.Progressbar(
            bottom,
            mode="determinate",
            length=180,
        )

        self.progress.pack(
            side="right",
            padx=(10, 10),
        )


        self.merge_button = ttk.Button(
            bottom,
            text="Create merged PDF...",
            command=self.start_merge,
        )

        self.merge_button.pack(
            side="right",
        )


    # --------------------------------------------------------
    # KEYBOARD SHORTCUTS
    # --------------------------------------------------------

    def _bind_shortcuts(self) -> None:

        self.bind(
            "<Control-o>",
            lambda _e: self.add_files(),
        )

        self.bind(
            "<Delete>",
            lambda _e: self.remove_selected(),
        )

        self.bind(
            "<Control-Up>",
            lambda _e: self.move_selected(-1),
        )

        self.bind(
            "<Control-Down>",
            lambda _e: self.move_selected(1),
        )


    # --------------------------------------------------------
    # ADD FILES
    # --------------------------------------------------------

    def add_files(self) -> None:

        paths = filedialog.askopenfilenames(

            title="Select documents",

            filetypes=[

                (
                    "Supported documents",
                    "*.pdf *.doc *.docx *.docm *.rtf *.odt "
                    "*.xls *.xlsx *.xlsm *.xlsb *.ods "
                    "*.ppt *.pptx *.pptm *.odp "
                    "*.jpg *.jpeg *.png *.bmp *.tif *.tiff"
                ),

                (
                    "PDF files",
                    "*.pdf",
                ),

                (
                    "Word documents",
                    "*.doc *.docx *.docm *.rtf *.odt",
                ),

                (
                    "Excel workbooks",
                    "*.xls *.xlsx *.xlsm *.xlsb *.ods",
                ),

                (
                    "PowerPoint presentations",
                    "*.ppt *.pptx *.pptm *.odp",
                ),

                (
                    "Images",
                    "*.jpg *.jpeg *.png *.bmp *.tif *.tiff",
                ),

                (
                    "All files",
                    "*.*",
                ),
            ],
        )


        if not paths:
            return


        unsupported = []

        existing = {
            p.resolve()
            for p in self.files
        }


        for raw in paths:

            path = Path(raw)


            if (
                path.suffix.lower()
                not in SUPPORTED_EXTENSIONS
            ):

                unsupported.append(
                    path.name
                )

                continue


            resolved = path.resolve()


            if resolved not in existing:

                self.files.append(
                    path
                )

                existing.add(
                    resolved
                )


        self.refresh_tree()


        if unsupported:

            messagebox.showwarning(
                "Unsupported files",
                "These files were skipped:\n\n"
                + "\n".join(unsupported),
            )


    # --------------------------------------------------------
    # REMOVE
    # --------------------------------------------------------

    def remove_selected(self) -> None:

        selected = self.tree.selection()

        if not selected:
            return


        indices = sorted(
            (
                self.tree.index(item)
                for item in selected
            ),
            reverse=True,
        )


        for index in indices:

            if (
                0 <= index
                < len(self.files)
            ):

                self.files.pop(index)


        self.refresh_tree()


    # --------------------------------------------------------
    # CLEAR
    # --------------------------------------------------------

    def clear_files(self) -> None:

        self.files.clear()

        self.refresh_tree()


    # --------------------------------------------------------
    # MOVE ITEMS
    # --------------------------------------------------------

    def move_selected(
        self,
        direction: int
    ) -> None:

        if direction not in (-1, 1):
            return


        selected = sorted(
            self.tree.index(item)
            for item in self.tree.selection()
        )


        if not selected:
            return


        if direction == -1:

            if selected[0] == 0:
                return


            for idx in selected:

                self.files[idx - 1], self.files[idx] = (
                    self.files[idx],
                    self.files[idx - 1],
                )


            new_selected = [
                idx - 1
                for idx in selected
            ]


        else:

            if selected[-1] == len(self.files) - 1:
                return


            for idx in reversed(selected):

                self.files[idx + 1], self.files[idx] = (
                    self.files[idx],
                    self.files[idx + 1],
                )


            new_selected = [
                idx + 1
                for idx in selected
            ]


        self.refresh_tree(
            new_selected
        )


    # --------------------------------------------------------
    # REFRESH FILE LIST
    # --------------------------------------------------------

    def refresh_tree(
        self,
        selected_indices=None
    ) -> None:

        for item in self.tree.get_children():

            self.tree.delete(item)


        for i, path in enumerate(
            self.files,
            start=1,
        ):

            self.tree.insert(

                "",
                "end",

                values=(

                    i,

                    path.name,

                    path.suffix
                    .lower()
                    .lstrip(".")
                    .upper()
                    or "FILE",

                    str(path.parent),
                ),
            )


        if selected_indices:

            children = self.tree.get_children()

            valid = [

                children[i]

                for i in selected_indices

                if (
                    0 <= i
                    < len(children)
                )
            ]


            if valid:

                self.tree.selection_set(
                    valid
                )

                self.tree.focus(
                    valid[0]
                )

                self.tree.see(
                    valid[0]
                )


        number = len(self.files)


        self.status_var.set(
            f"{number} file"
            f"{'s' if number != 1 else ''} selected"
        )


    # --------------------------------------------------------
    # DRAG AND DROP REORDERING
    # --------------------------------------------------------

    def _drag_start(
        self,
        event
    ) -> None:

        self._drag_item = (
            self.tree.identify_row(
                event.y
            )
        )


    def _drag_motion(
        self,
        event
    ) -> None:

        if not self._drag_item:
            return


        target = (
            self.tree.identify_row(
                event.y
            )
        )


        if (
            not target
            or target == self._drag_item
        ):
            return


        source_index = (
            self.tree.index(
                self._drag_item
            )
        )


        target_index = (
            self.tree.index(
                target
            )
        )


        item = self.files.pop(
            source_index
        )


        self.files.insert(
            target_index,
            item,
        )


        self.refresh_tree(
            [target_index]
        )


        self._drag_item = (
            self.tree.get_children()[
                target_index
            ]
        )


    def _drag_end(
        self,
        _event
    ) -> None:

        self._drag_item = None


    # --------------------------------------------------------
    # BUSY MODE
    # --------------------------------------------------------

    def set_busy(
        self,
        busy: bool
    ) -> None:

        self._busy = busy

        state = (
            "disabled"
            if busy
            else "normal"
        )


        self.add_button.configure(
            state=state
        )


        self.merge_button.configure(
            state=state
        )


    # --------------------------------------------------------
    # START MERGE
    # --------------------------------------------------------

    def start_merge(self) -> None:

        if self._busy:
            return


        if not self.files:

            messagebox.showinfo(
                "No files",
                "Add at least one document first.",
            )

            return


        output = filedialog.asksaveasfilename(

            title="Save merged PDF",

            defaultextension=".pdf",

            initialfile="merged.pdf",

            filetypes=[
                (
                    "PDF file",
                    "*.pdf",
                )
            ],
        )


        if not output:
            return


        output_path = Path(
            output
        )


        input_resolved = {
            p.resolve()
            for p in self.files
        }


        try:

            if (
                output_path.resolve()
                in input_resolved
            ):

                messagebox.showerror(
                    "Invalid output",
                    "The output PDF cannot overwrite "
                    "one of the input files.",
                )

                return

        except FileNotFoundError:
            pass


        self.set_busy(
            True
        )


        self.progress.configure(
            maximum=len(self.files) + 1,
            value=0,
        )


        files_snapshot = list(
            self.files
        )


        threading.Thread(

            target=self._merge_worker,

            args=(
                files_snapshot,
                output_path,
            ),

            daemon=True,

        ).start()


    # --------------------------------------------------------
    # UPDATE UI FROM BACKGROUND THREAD
    # --------------------------------------------------------

    def _ui(
        self,
        callback,
        *args
    ) -> None:

        self.after(
            0,
            callback,
            *args,
        )


    def _set_status(
        self,
        text,
        progress_value=None
    ) -> None:

        self.status_var.set(
            text
        )


        if progress_value is not None:

            self.progress.configure(
                value=progress_value
            )


    # --------------------------------------------------------
    # CONVERT AND MERGE
    # --------------------------------------------------------

    def _merge_worker(
        self,
        files,
        output_path
    ) -> None:

        try:

            with tempfile.TemporaryDirectory(
                prefix="merge_documents_"
            ) as tmp:

                tmp_dir = Path(
                    tmp
                )

                pdfs = []


                for idx, source in enumerate(
                    files,
                    start=1,
                ):

                    self._ui(

                        self._set_status,

                        (
                            f"Preparing "
                            f"{idx}/{len(files)}: "
                            f"{source.name}"
                        ),

                        idx - 1,
                    )


                    if not source.exists():

                        raise RuntimeError(
                            f"File no longer exists: "
                            f"{source}"
                        )


                    target = unique_pdf_path(
                        tmp_dir,
                        source,
                        idx,
                    )


                    convert_to_pdf(
                        source,
                        target,
                    )


                    pdfs.append(
                        target
                    )


                    self._ui(

                        self._set_status,

                        (
                            f"Prepared "
                            f"{idx}/{len(files)}: "
                            f"{source.name}"
                        ),

                        idx,
                    )


                self._ui(
                    self._set_status,
                    "Merging PDFs...",
                    len(files),
                )


                pages = merge_pdfs(
                    pdfs,
                    output_path,
                )


                self._ui(

                    self._set_status,

                    f"Done: {pages} pages",

                    len(files) + 1,
                )


                self._ui(
                    self._merge_success,
                    output_path,
                    pages,
                )


        except Exception as exc:

            detail = "".join(
                traceback.format_exception_only(
                    type(exc),
                    exc,
                )
            ).strip()


            self._ui(
                self._merge_failed,
                detail,
            )


    # --------------------------------------------------------
    # SUCCESS
    # --------------------------------------------------------

    def _merge_success(
        self,
        output_path,
        pages
    ) -> None:

        self.set_busy(
            False
        )


        messagebox.showinfo(

            "PDF created (take that Adobe!)",

            (
                f"Created {output_path.name}\n\n"
                f"{pages} pages\n\n"
                f"Saved to:\n"
                f"{output_path}"
            ),
        )


    # --------------------------------------------------------
    # FAILURE
    # --------------------------------------------------------

    def _merge_failed(
        self,
        detail
    ) -> None:

        self.set_busy(
            False
        )


        self.status_var.set(
            "Could not create PDF"
        )


        messagebox.showerror(
            "Merge failed",
            detail,
        )


# ============================================================
# START APPLICATION
# ============================================================

def main() -> None:

    app = MergeDocumentsApp()

    app.mainloop()


if __name__ == "__main__":
    main()