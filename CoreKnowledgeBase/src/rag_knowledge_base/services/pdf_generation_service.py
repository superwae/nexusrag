"""
PDF Generation Service
Converts HTML templates to PDF format using reportlab + html2text (pure Python)
"""
import io
import os
from typing import Optional
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from bs4 import BeautifulSoup
import re


class PDFGenerationService:
    """Service for converting HTML templates to PDF using pure Python"""

    def __init__(self):
        """Initialize PDF generation service"""
        self.styles = getSampleStyleSheet()

        # Add custom styles
        self.styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=24,
            textColor='#333333',
            spaceAfter=30,
            alignment=TA_CENTER
        ))

        self.styles.add(ParagraphStyle(
            name='CustomHeading',
            parent=self.styles['Heading2'],
            fontSize=16,
            textColor='#333333',
            spaceAfter=12,
            spaceBefore=12
        ))

        self.styles.add(ParagraphStyle(
            name='CustomBody',
            parent=self.styles['BodyText'],
            fontSize=11,
            alignment=TA_JUSTIFY,
            spaceAfter=12
        ))

    def _clean_html(self, html_content: str) -> str:
        """Remove HTML tags and extract text content"""
        soup = BeautifulSoup(html_content, 'html.parser')

        # Remove script and style tags
        for script in soup(['script', 'style']):
            script.decompose()

        return soup

    def _html_to_flowables(self, html_content: str):
        """Convert HTML to reportlab flowables (paragraphs, spacers, etc.)"""
        soup = self._clean_html(html_content)
        flowables = []

        # Extract title
        title = soup.find('title')
        if title:
            flowables.append(Paragraph(title.get_text(), self.styles['CustomTitle']))
            flowables.append(Spacer(1, 0.5*cm))

        # Process body content
        body = soup.find('body') or soup

        for element in body.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'div', 'li', 'br']):
            text = element.get_text().strip()

            if not text:
                continue

            # Handle headings
            if element.name in ['h1', 'h2', 'h3', 'h4']:
                flowables.append(Spacer(1, 0.3*cm))
                flowables.append(Paragraph(text, self.styles['CustomHeading']))

            # Handle paragraphs
            elif element.name in ['p', 'div', 'li']:
                # Clean up text
                text = re.sub(r'\s+', ' ', text)
                if text:
                    flowables.append(Paragraph(text, self.styles['CustomBody']))

            # Handle line breaks
            elif element.name == 'br':
                flowables.append(Spacer(1, 0.2*cm))

        # If no content found, add a simple message
        if not flowables:
            flowables.append(Paragraph("Template content could not be extracted.", self.styles['CustomBody']))

        return flowables

    def html_to_pdf(self, html_content: str, template_name: str = "template") -> bytes:
        """
        Convert HTML content to PDF bytes using pure Python.

        Args:
            html_content: HTML string to convert
            template_name: Name of the template (used for metadata)

        Returns:
            bytes: PDF file content

        Raises:
            Exception: If PDF generation fails
        """
        try:
            print(f"🔄 Generating PDF for template: {template_name}")

            # Create a BytesIO buffer
            buffer = io.BytesIO()

            # Create PDF document
            doc = SimpleDocTemplate(
                buffer,
                pagesize=A4,
                rightMargin=2*cm,
                leftMargin=2*cm,
                topMargin=2*cm,
                bottomMargin=2*cm,
                title=template_name
            )

            # Convert HTML to flowables
            flowables = self._html_to_flowables(html_content)

            # Build PDF
            doc.build(flowables)

            # Get PDF bytes
            pdf_bytes = buffer.getvalue()
            buffer.close()

            print(f"✓ PDF generated successfully ({len(pdf_bytes)} bytes)")
            return pdf_bytes

        except Exception as e:
            print(f"❌ Error generating PDF: {e}")
            import traceback
            traceback.print_exc()
            raise Exception(f"Failed to generate PDF: {str(e)}")

    def html_file_to_pdf(self, html_file_path: str, template_name: str = "template") -> bytes:
        """
        Convert HTML file to PDF bytes.

        Args:
            html_file_path: Path to HTML file
            template_name: Name of the template

        Returns:
            bytes: PDF file content

        Raises:
            FileNotFoundError: If HTML file not found
            Exception: If PDF generation fails
        """
        try:
            if not os.path.exists(html_file_path):
                raise FileNotFoundError(f"HTML file not found: {html_file_path}")

            print(f"📄 Reading HTML file: {html_file_path}")

            with open(html_file_path, 'r', encoding='utf-8') as f:
                html_content = f.read()

            return self.html_to_pdf(html_content, template_name)

        except Exception as e:
            print(f"❌ Error converting HTML file to PDF: {e}")
            raise

    def save_pdf(self, pdf_bytes: bytes, output_path: str) -> str:
        """
        Save PDF bytes to file.

        Args:
            pdf_bytes: PDF content as bytes
            output_path: Path where to save the PDF

        Returns:
            str: Path to saved PDF file

        Raises:
            Exception: If saving fails
        """
        try:
            with open(output_path, 'wb') as f:
                f.write(pdf_bytes)

            print(f"✓ PDF saved to: {output_path}")
            return output_path

        except Exception as e:
            print(f"❌ Error saving PDF: {e}")
            raise Exception(f"Failed to save PDF: {str(e)}")


# Example usage
if __name__ == "__main__":
    # Test the service
    service = PDFGenerationService()

    # Test HTML to PDF
    test_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Test Template</title>
    </head>
    <body>
        <h1>Test Template</h1>
        <p>This is a test template for PDF generation using pure Python.</p>

        <h2>Section 1</h2>
        <p>This section demonstrates paragraph rendering with proper formatting and spacing.</p>

        <h2>Section 2</h2>
        <p>Another section with more content to show how the PDF handles multiple paragraphs and headings.</p>

        <p>Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.</p>
    </body>
    </html>
    """

    try:
        pdf_bytes = service.html_to_pdf(test_html, "test_template")
        print(f"✓ Generated {len(pdf_bytes)} bytes of PDF")

        # Save to file
        service.save_pdf(pdf_bytes, "/tmp/test_template.pdf")
        print("✓ Test completed successfully!")
        print("✓ PDF saved to: /tmp/test_template.pdf")

    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
