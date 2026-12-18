"""Checks that PDF output is derived from one Markdown, not report-specific strings."""
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from pypdf import PdfReader

RENDERER=Path(__file__).with_name('render_markdown_pdf.py')
SPEC=importlib.util.spec_from_file_location('renderer',RENDERER)
MODULE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class MarkdownPdfTests(unittest.TestCase):
    def test_literal_input_remains_literal(self):
        value='Texto neutral `variable_123` y **contenido único**.'
        rendered=MODULE.inline(value)
        self.assertIn('variable_123',rendered)
        self.assertIn('contenido único',rendered)
        self.assertNotIn('ServiceDesk',rendered)

    def test_pdf_has_only_source_specific_content(self):
        with tempfile.TemporaryDirectory(prefix='md-pdf-',dir=Path(__file__).parent) as work:
            root=Path(work)
            source=root/'input.md';pdf=root/'output.pdf'
            source.write_text('# Documento Alfa\n\n**Nombre:** Persona de prueba\n\n**Dato:** marcador-cubierta\n\n<!-- pagebreak -->\n\n# Capítulo Beta\n\nEl contenido único procede del archivo Markdown.\n\n```mermaid\nflowchart LR\n a["Nodo Uno"]\n b["Nodo Dos"]\n a --> b\n```\n',encoding='utf-8')
            subprocess.run([sys.executable,str(RENDERER),'--source',str(source),'--output',str(pdf)],check=True,capture_output=True)
            text='\n'.join(p.extract_text() or '' for p in PdfReader(str(pdf)).pages)
            for expected in ['Documento Alfa','Persona de prueba','marcador-cubierta','Capítulo Beta','Nodo Uno','Nodo Dos']:
                self.assertIn(expected,text)
            for unexpected in ['ServiceDesk','Juan Granda','156.35.165.37','PostgreSQL','OneDrive']:
                self.assertNotIn(unexpected,text)

    def test_markdown_cover_link_has_exact_pdf_target(self):
        target='https://example.test/video?x=1&y=two'
        with tempfile.TemporaryDirectory(prefix='md-link-',dir=Path(__file__).parent) as work:
            source=Path(work)/'input.md';pdf=Path(work)/'output.pdf'
            source.write_text('# Documento Alfa\n\n**Video:** [ENLACE]('+target+')\n\n<!-- pagebreak -->\n\n# Contenido\n\nTexto de prueba.\n',encoding='utf-8')
            subprocess.run([sys.executable,str(RENDERER),'--source',str(source),'--output',str(pdf)],check=True,capture_output=True)
            reader=PdfReader(str(pdf));cover=reader.pages[0]
            self.assertIn('ENLACE',cover.extract_text())
            self.assertNotIn('[ENLACE](',cover.extract_text())
            targets=[a.get_object()['/A']['/URI'] for a in cover.get('/Annots',[]) if '/A' in a.get_object()]
            self.assertEqual(targets,[target])

    def test_markdown_cover_link_in_inline_code_has_no_pdf_uri(self):
        literal='[label](https://example.test)'
        with tempfile.TemporaryDirectory(prefix='md-code-link-',dir=Path(__file__).parent) as work:
            source=Path(work)/'input.md';pdf=Path(work)/'output.pdf'
            source.write_text('# Documento Alfa\n\n**Example:** `'+literal+'`\n\n<!-- pagebreak -->\n\n# Contenido\n\nTexto de prueba.\n',encoding='utf-8')
            subprocess.run([sys.executable,str(RENDERER),'--source',str(source),'--output',str(pdf)],check=True,capture_output=True)
            reader=PdfReader(str(pdf))
            self.assertIn(literal,reader.pages[0].extract_text())
            targets=[a.get_object().get('/A',{}).get('/URI') for page in reader.pages for a in page.get('/Annots',[]) if a.get_object().get('/A',{}).get('/URI') is not None]
            self.assertEqual(targets,[])

    def test_bad_diagrams_are_not_silently_replaced(self):
        MODULE.register_fonts()
        with self.assertRaises(ValueError):
            MODULE.mermaid_diagram('flowchart TB\n a["A"]\n a --> missing')

    def test_grid_layout_and_labels_come_from_markdown(self):
        MODULE.register_fonts()
        drawing=MODULE.mermaid_diagram('flowchart TB\n %% layout: grid 2\n a["Primer<br/>detalle"]\n b["Segundo"]\n c["Tercero"]\n a --> b\n a --> c')
        labels=[item.text for item in drawing.contents if isinstance(item,MODULE.String)]
        self.assertIn('Primer',labels)
        self.assertIn('detalle',labels)
        self.assertIn('Segundo',labels)
        self.assertLess(drawing.height,320)

    def test_sequence_participants_and_messages_come_from_markdown(self):
        MODULE.register_fonts()
        drawing=MODULE.mermaid_diagram('sequenceDiagram\n participant a as Primero\n participant b as Segundo\n a->>b: Mensaje de prueba\n b-->>a: Respuesta de prueba')
        labels=[item.text for item in drawing.contents if isinstance(item,MODULE.String)]
        for label in ['Primero','Segundo','Mensaje de prueba','Respuesta de prueba']:
            self.assertIn(label,labels)


if __name__=='__main__':unittest.main()
