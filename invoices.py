"""One verified, no-overwrite XLSX per source document."""
import hashlib
import os
from pathlib import Path
import re
import tempfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

HEAD = ["Vendor", "Invoice", "Date", "Currency", "Total", "Source", "SHA256"]
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def extract(text):
    def field(pattern):
        found = {m.strip() for m in re.findall(pattern, text, re.I | re.M)}
        if len(found) != 1:
            raise ValueError("Missing or conflicting invoice fields. Review the original.")
        return found.pop()
    vendor = field(r"^(?:vendor|supplier|from|seller)[ \t]*:[ \t]*(.{1,100})$")
    number = field(r"^invoice[ \t]*(?:number|no\.?|id|#|:)[ :#\t]*([\w./-]+)[ \t]*$")
    date = field(r"^(?:invoice[ \t]+date|date issued|date)[ :\t]+([\w ,./-]{5,32})$")
    total = field(r"^(?:grand total|invoice total|total due|total|amount due)[ :\t]+(.{1,40})$")
    amount = re.fullmatch(r"([A-Z]{3}|€|£|₹)\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)",total)
    if not amount:
        raise ValueError("Expected explicit currency and decimal amount. Check the original.")
    currency, value = amount.groups()
    value = value.replace(",","")
    if len(value) > 15:
        raise ValueError("Amount too large for reliable spreadsheet precision")
    return [vendor,number,date,{"€":"EUR","£":"GBP","₹":"INR"}.get(currency,currency),value]


def write(path, values):
    book = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    def rel(kind, dest):
        return f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/{kind}" Target="{dest}"/></Relationships>'
    def row(num, fields):
        cells = []
        for col,v in zip("ABCDEFG", fields):
            if col == "E" and num == 2:
                cells.append(f'<c r="E2"><v>{v}</v></c>')
            else:
                cells.append(f'<c r="{col}{num}" t="inlineStr"><is><t>{escape(v)}</t></is></c>')
        return f'<row r="{num}">'+''.join(cells)+'</row>'
    with ZipFile(path,"w",ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",f'''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="{book}.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{book}.worksheet+xml"/></Types>''')
        z.writestr("_rels/.rels",rel("officeDocument","xl/workbook.xml"))
        z.writestr("xl/_rels/workbook.xml.rels",rel("worksheet","worksheets/sheet1.xml"))
        z.writestr("xl/workbook.xml",f'<workbook xmlns="{NS}" xmlns:r="{REL}"><sheets><sheet name="Invoice" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/worksheets/sheet1.xml",f'<worksheet xmlns="{NS}"><cols><col min="1" max="7" width="26" customWidth="1"/></cols><sheetData>'+row(1,HEAD)+row(2,values)+'</sheetData></worksheet>')


def verify(path, values):
    with ZipFile(path) as z:
        if z.testzip():
            raise ValueError("Workbook corruption")
        tree = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        if [n.text for n in tree.iter() if n.tag in (f"{{{NS}}}t",f"{{{NS}}}v")] != HEAD+values:
            raise ValueError("Spreadsheet readback mismatch")


def export(source, root, reader, approve, filename="latest", correct=None):
    if filename == "latest":
        files = [p for p in source.iterdir() if not p.name.startswith(".") and
                 re.search("invoice|bill",p.stem,re.I) and p.suffix.lower() in (".pdf",".txt",".jpg",".jpeg",".png")
                 and not p.is_symlink() and p.is_file()]
        if not files:
            raise ValueError("No named invoice in Downloads. Specify the exact filename.")
        def added(p):
            stat = p.stat()
            return (getattr(stat,"st_birthtime",stat.st_mtime),p.name)
        filename = max(files,key=added).name
    p = source/filename
    if (Path(filename).name != filename or filename.startswith(".") or p.is_symlink()
            or not p.is_file() or p.suffix.lower() not in (".pdf",".txt",".jpg",".jpeg",".png")):
        raise ValueError("Expected a regular invoice file in Downloads")
    approve("Read invoice",{"source":str(p)})
    with p.open("rb") as f:
        data = f.read(25000001)
    if len(data)>25000000:
        raise ValueError("Invoice exceeds 25 MB")
    digest = hashlib.sha256(data).hexdigest()
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder)/("input"+p.suffix.lower())
        copy.write_bytes(data)
        text = data.decode("utf-8-sig") if copy.suffix==".txt" else reader(copy)
        try:
            fields = extract(text.replace("\r","").strip())
        except ValueError:
            if correct is None:
                raise
            fields = extract(correct(filename))
        values = fields+[filename,digest]
    dest = root/("Invoice-"+digest[:20]+".xlsx")
    approve("Export invoice",dict(zip(HEAD,values),output=str(dest)))
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp)/"invoice.xlsx"
        write(staged,values)
        verify(staged,values)
        try:
            os.link(staged,dest)
            status = "created"
        except FileExistsError:
            if dest.is_symlink() or not dest.is_file() or dest.stat().st_size>100000:
                raise ValueError("Output occupied")
            if dest.read_bytes()!=staged.read_bytes():
                # ZIP timestamps vary. Only accept our exact member set and bytes.
                with ZipFile(dest) as a, ZipFile(staged) as b:
                    if a.namelist()!=b.namelist() or any(a.getinfo(n).file_size!=b.getinfo(n).file_size or a.read(n)!=b.read(n) for n in b.namelist()):
                        raise ValueError("Existing workbook differs. Original preserved.")
            status = "already exported"
        verify(dest,values)
    return {"status":status,"path":str(dest),"verified":True}
