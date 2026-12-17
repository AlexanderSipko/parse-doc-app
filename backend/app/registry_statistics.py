"""Excel formulas over a fixed export. Only application-owned expressions are formulas."""
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def append_statistics(book, staff):
    events = book["События"]
    last = max(2, events.max_row)
    sheet = book.create_sheet("Статистика")
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "B3"
    for col, width in enumerate((18, 30, 18, 19, 20, 20, 17), 1):
        sheet.column_dimensions[get_column_letter(col)].width = width

    def band(index, title):
        sheet.merge_cells(start_row=index, start_column=1, end_row=index, end_column=7)
        cell = sheet.cell(index, 1, title)
        cell.fill = PatternFill("solid", fgColor="114870")
        cell.font = Font(bold=True, color="FFFFFF", size=12)
        cell.alignment = Alignment(vertical="center", indent=1)
        sheet.row_dimensions[index].height = 26

    def series(col):
        return f"'События'!${col}$2:${col}${last}"

    code, user, ocr, first, duration = map(series, ("J", "F", "M", "O", "P"))
    band(1, "Статистика  ·  все события выгрузки")
    band(2, "01    Проверка документов")
    decimal = '#,##0.000'
    integer = '#,##0'

    def metric(index, label, formula, note, fmt=integer):
        for start, end in [(1, 2), (4, 7)]:
            sheet.merge_cells(start_row=index, start_column=start, end_row=index, end_column=end)
        sheet.cell(index, 1, label)
        result = sheet.cell(index, 3, "=" + formula)
        result.number_format = fmt
        result.font = Font(bold=True, color="114870")
        result.fill = PatternFill("solid", fgColor="EDF6FC")
        sheet.cell(index, 4, note).font = Font(color="494C4B", size=10)
        sheet.row_dimensions[index].height = 23

    metric(3, "Уникальные документы", f"SUM({first})", "По ID поступления с успешным сохранением")
    metric(4, "Завершённые проверки", f'COUNTIF({code},"verify")', "Включая сохранения после исправлений")
    metric(5, "Повторные проверки", "C4-C3", "Все сохранения после первого по тому же ID")
    metric(6, "Среднее время проверки, с", f'IFERROR(AVERAGE({duration}),"")', "Только завершённые проверки с замером", decimal)
    metric(7, "Медиана времени проверки, с", f'IF(COUNT({duration}),MEDIAN({duration}),"")', "Половина проверок заняла не больше этого времени", decimal)
    metric(8, "90-й перцентиль, с", f'IF(COUNT({duration}),PERCENTILE({duration},0.9),"")', "Порог для 90 % проверок", decimal)
    metric(9, "Общее время проверки, ч", f'SUM({duration})/3600', "Время видимой формы, включая простой", decimal)
    metric(10, "Проверок за час открытой формы", 'IFERROR(3600/C6,"")', "Расчётный темп без ожидания распознавания", "0.0")

    band(11, "02    Распознавание и печать")
    metric(12, "Среднее распознавание, с", f'IFERROR(AVERAGEIF({code},"recognition_end",{ocr}),"")', "Одна успешная попытка", decimal)
    metric(13, "Общее время распознавания, с", f"SUM({ocr})", "Все измеренные попытки, включая неудачные", decimal)
    for index, (action, label, note) in enumerate([
        ("recognition_end", "Успешные распознавания", "Включая успешные повторы"),
        ("recognition_retry", "Повторные запуски", "После поворота или разделения листов"),
        ("recognition_error", "Ошибки распознавания", "Включая отклонённые файлы"),
        ("letter_generated", "Сформировано писем", "Включая повторные выгрузки и письма в ZIP"),
        ("print", "Подтверждено печатей", "Ручные отметки сотрудников"),
    ], 14):
        metric(index, label, f'COUNTIF({code},"{action}")', note)

    band(19, "03    Проверки по сотрудникам  ·  время видимой формы")
    for col, title in enumerate(("ID сотрудника", "Сотрудник", "Проверок", "С замером", "Среднее, с", "Часы проверки", "Проверок/ч"), 1):
        cell = sheet.cell(20, col, title)
        cell.font = Font(bold=True, color="114870")
        cell.fill = PatternFill("solid", fgColor="BADCEE")
    for index, (uid, name) in enumerate(sorted(staff.items()), 21):
        sheet.cell(index, 1, uid)
        sheet.cell(index, 2, name).data_type = "s"
        sheet.cell(index, 2).alignment = Alignment(wrap_text=True)
        sheet.cell(index, 3, f'=COUNTIFS({user},A{index},{code},"verify")')
        sheet.cell(index, 4, f'=COUNTIFS({user},A{index},{duration},"<>")')
        sheet.cell(index, 5, f'=IFERROR(AVERAGEIF({user},A{index},{duration}),"")').number_format = decimal
        sheet.cell(index, 6, f'=SUMIF({user},A{index},{duration})/3600').number_format = decimal
        sheet.cell(index, 7, f'=IFERROR(3600/E{index},"")').number_format = "0.0"
    if staff:
        sheet.auto_filter.ref = f"A20:G{20 + len(staff)}"
    book.calculation.fullCalcOnLoad = True
    book.calculation.calcMode = "auto"
