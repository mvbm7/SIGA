from datetime import date, datetime, time

from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
BRL = '"R$" #,##0.00'
DATE = "dd/mm/yyyy"
DATETIME = "dd/mm/yyyy hh:mm"
TIME = "hh:mm:ss"
MONTH = "mm/yyyy"
PERCENT = "0.00%"
INTEGER = "#,##0"

NAVY = PatternFill("solid", fgColor="0F172A")
BLUE = PatternFill("solid", fgColor="1D4ED8")
STRIPE = PatternFill("solid", fgColor="F1F5F9")
WHITE = Font(name="Calibri", bold=True, color="FFFFFF")
BODY = Font(name="Calibri", color="0F172A")
ROW_BORDER = Border(bottom=Side(style="hair", color="E2E8F0"))
TEXT = Alignment(vertical="center", wrap_text=True)
NUMBER = Alignment(vertical="center", horizontal="right")


def value_cell(sheet, value):
    if isinstance(value, str):
        cell = WriteOnlyCell(sheet, value=ILLEGAL_CHARACTERS_RE.sub("", value))
        cell.data_type = "s"
        return cell
    return WriteOnlyCell(sheet, value=value)


def styled_sheet(workbook, title, heading, headers, widths, rows, format_for=None):
    sheet = workbook.create_sheet(title)
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "A3"
    last_column = get_column_letter(len(headers))
    sheet.merged_cells.add(f"A1:{last_column}1")
    for index, size in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = size
    sheet.row_dimensions[1].height = 30
    sheet.row_dimensions[2].height = 24
    banner = value_cell(sheet, heading)
    banner.fill, banner.font, banner.alignment = NAVY, Font(name="Calibri", size=15, bold=True, color="FFFFFF"), TEXT
    sheet.append([banner])

    labels = []
    for value in headers:
        cell = value_cell(sheet, value)
        cell.fill, cell.font, cell.alignment = BLUE, WHITE, TEXT
        labels.append(cell)
    sheet.append(labels)

    last_row = 2
    for row_index, values in enumerate(rows, 3):
        line = []
        for index, value in enumerate(values):
            cell = value_cell(sheet, value)
            cell.font, cell.border = BODY, ROW_BORDER
            cell.alignment = TEXT if isinstance(value, str) else NUMBER
            if row_index % 2 == 0:
                cell.fill = STRIPE
            picked = format_for(values, index) if format_for else None
            if picked is None:
                if isinstance(value, datetime):
                    picked = DATETIME
                elif isinstance(value, date):
                    picked = DATE
                elif isinstance(value, time):
                    picked = TIME
                elif isinstance(value, int):
                    picked = INTEGER
            if picked:
                cell.number_format = picked
            line.append(cell)
        sheet.append(line)
        last_row = row_index
    sheet.auto_filter.ref = f"A2:{last_column}{last_row}"
    sheet.print_title_rows = "1:2"
    return sheet
