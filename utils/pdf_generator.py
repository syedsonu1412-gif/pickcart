# # utils/pdf_generator.py
# from fpdf import FPDF

# def generate_pdf(filename, text):
#     pdf = FPDF()
#     pdf.add_page()
#     pdf.set_font("Arial", size=12)
#     pdf.multi_cell(0, 10, text)
#     pdf.output(filename)


from io import BytesIO
from xhtml2pdf import pisa

def generate_pdf_bytes(html_content):
    pdf_buffer = BytesIO()
    pisa.CreatePDF(html_content, dest=pdf_buffer)
    pdf_buffer.seek(0)
    return pdf_buffer.getvalue()
