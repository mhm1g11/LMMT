"""Create harmless DOCX/XLSX fixtures for source and frozen import checks."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED


def create_office_fixtures(root):
    root = Path(root)
    root.mkdir(parents=True,exist_ok=True)
    contents = "http://schemas.openxmlformats.org/package/2006/content-types"
    rel = "http://schemas.openxmlformats.org/package/2006/relationships"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    word = {
      "[Content_Types].xml":f'<Types xmlns="{contents}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
      "_rels/.rels":f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="word/document.xml"/></Relationships>',
      "word/document.xml":'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>LMPT packaged Word conversion</w:t></w:r></w:p><w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>'}
    excel = {
      "[Content_Types].xml":f'<Types xmlns="{contents}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
      "_rels/.rels":f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
      "xl/workbook.xml":f'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{office}"><sheets><sheet name="Test" sheetId="1" r:id="rId1"/></sheets></workbook>',
      "xl/_rels/workbook.xml.rels":f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{office}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
      "xl/worksheets/sheet1.xml":'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols><col min="1" max="1" width="55" customWidth="1"/></cols><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>LMPT packaged Excel conversion</t></is></c><c r="B1"><v>42</v></c></row></sheetData></worksheet>'}
    result = []
    for name,entries in (("word.docx",word),("excel.xlsx",excel)):
        path = root/name
        with ZipFile(path,"w",ZIP_DEFLATED) as archive:
            for key,value in entries.items():
                archive.writestr(key,'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+value)
        result.append(path)
    return result


if __name__ == "__main__":
    import sys
    print(*create_office_fixtures(sys.argv[1]),sep="\n")
