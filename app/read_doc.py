"""No macros, native office applications, thumbnails or network access."""
import io
import sys
import zipfile
import re

def parse(data,kind):
    if kind=='.pdf':
        if not data.startswith(b'%PDF-'):raise ValueError()
        from pypdf import PdfReader
        doc=PdfReader(io.BytesIO(data),strict=False)
        if doc.is_encrypted:raise ValueError()
        result=''
        for page in doc.pages[:24]:
            result+='\n'+(page.extract_text() or '')
            if len(result)>120000:break
        return result
    if kind=='.docx':
        import xml.etree.ElementTree as ET
        with zipfile.ZipFile(io.BytesIO(data)) as doc:
            if len(doc.infolist())>2048 or doc.getinfo('word/document.xml').file_size>4500000:raise ValueError()
            xml=doc.read('word/document.xml')
        if b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():raise ValueError()
        return '\n'.join(''.join(t.text or '' for t in p.iter() if t.tag.endswith('}t'))
            for p in ET.fromstring(xml).iter() if p.tag.endswith('}p'))
    if kind in ('.txt','.md'):return data.decode('utf-8-sig')
    raise ValueError()

if __name__=='__main__':
    try:
        result=parse(sys.stdin.buffer.read(6*1024**2+1),sys.argv[1])
        sys.stdout.buffer.write(re.sub(r'[ \t]+',' ',result.strip())[:125000].encode('utf8'))
    except Exception:sys.exit(1)
