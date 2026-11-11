import json
import docx
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
import openpyxl
import re
import uuid
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from pathlib import Path
from backend.app.core.config import settings
from backend.app.schemas.questionnaire import QuestionnaireData
from backend.app.services.sur2 import export_sur2_bytes

class ExportService:
    """问卷多格式转换与导出引擎"""

    @staticmethod
    def _output_path(questionnaire: QuestionnaireData, extension: str, owner_id: str | None = None) -> Path:
        """Create a non-colliding export path scoped to the owning user."""
        owner_key = re.sub(r'[^A-Za-z0-9_-]+', '_', owner_id or 'legacy')
        questionnaire_key = re.sub(r'[^A-Za-z0-9_-]+', '_', questionnaire.id or 'questionnaire')
        directory = settings.EXPORT_DIR / owner_key
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{questionnaire_key}-{uuid.uuid4().hex}.{extension}"

    @classmethod
    def export_docx(cls, questionnaire: QuestionnaireData, owner_id: str | None = None) -> Path:
        """导出为规范排版的 Word 文档"""
        doc = docx.Document()

        # 标题
        title_p = doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title_p.add_run(questionnaire.title)
        run.font.size = Pt(18)
        run.font.bold = True
        run.font.color.rgb = RGBColor(17, 24, 39)

        # 副标题与说明
        if questionnaire.subtitle:
            sub_p = doc.add_paragraph()
            sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            sub_run = sub_p.add_run(questionnaire.subtitle)
            sub_run.font.size = Pt(10.5)
            sub_run.font.color.rgb = RGBColor(107, 114, 128)

        if questionnaire.description:
            desc_p = doc.add_paragraph()
            desc_run = desc_p.add_run(f"说明：{questionnaire.description}")
            desc_run.font.size = Pt(9.5)
            desc_run.font.color.rgb = RGBColor(100, 116, 139)
            doc.add_paragraph() # 空行

        # 题目列表
        for q in questionnaire.questions:
            q_p = doc.add_paragraph()
            req_tag = "【必填】" if q.isRequired else "【选填】"
            type_tag = (
                "单选题" if q.type == "single_choice" else
                "多选题" if q.type == "multiple_choice" else
                "评分题" if q.type == "rating" else "问答题"
            )
            
            q_run = q_p.add_run(f"{q.number}. {q.title}  {req_tag} [{type_tag}]")
            q_run.font.bold = True
            q_run.font.size = Pt(11)

            if q.description:
                d_p = doc.add_paragraph()
                d_run = d_p.add_run(f"   提示：{q.description}")
                d_run.font.size = Pt(9)
                d_run.font.italic = True
                d_run.font.color.rgb = RGBColor(120, 120, 120)

            # 选项
            if q.options:
                for opt in q.options:
                    opt_p = doc.add_paragraph()
                    bullet = "○" if q.type == "single_choice" else "□"
                    opt_run = opt_p.add_run(f"   {bullet} {opt.code}. {opt.label}")
                    opt_run.font.size = Pt(10)
                    if opt.hasInput:
                        input_run = opt_p.add_run("  [ ____________________ ]")
                        input_run.font.color.rgb = RGBColor(150, 150, 150)
            elif q.type == "rating":
                rate_p = doc.add_paragraph()
                rate_run = rate_p.add_run("   ★ 1分   ★ 2分   ★ 3分   ★ 4分   ★ 5分")
                rate_run.font.size = Pt(10)
                rate_run.font.color.rgb = RGBColor(234, 179, 8)
            elif q.type == "text":
                text_p = doc.add_paragraph()
                text_run = text_p.add_run("   回答：_____________________________________________________\n   __________________________________________________________")
                text_run.font.color.rgb = RGBColor(160, 160, 160)

            doc.add_paragraph() # 题间空行

        output_path = cls._output_path(questionnaire, 'docx', owner_id)
        doc.save(output_path)
        return output_path

    @classmethod
    def export_excel(cls, questionnaire: QuestionnaireData, owner_id: str | None = None) -> Path:
        """导出为 Excel 题库表格"""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "问卷题库字典"

        headers = ["题号", "题型", "题干", "必填", "选项编码", "选项内容", "包含输入框", "关联跳题"]
        ws.append(headers)

        # 样式定义
        header_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        header_font = Font(name="微软雅黑", size=11, bold=True, color="0F172A")
        body_font = Font(name="微软雅黑", size=10)
        thin_border = Border(
            left=Side(style='thin', color='CBD5E1'),
            right=Side(style='thin', color='CBD5E1'),
            top=Side(style='thin', color='CBD5E1'),
            bottom=Side(style='thin', color='CBD5E1')
        )

        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_num)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

        row_idx = 2
        for q in questionnaire.questions:
            q_type_str = (
                "单选题" if q.type == "single_choice" else
                "多选题" if q.type == "multiple_choice" else
                "评分题" if q.type == "rating" else "问答题"
            )
            req_str = "是" if q.isRequired else "否"
            logic_str = "有联动规则" if q.logicRules and len(q.logicRules) > 0 else ""

            if q.options and len(q.options) > 0:
                for opt in q.options:
                    ws.append([
                        q.number,
                        q_type_str,
                        q.title,
                        req_str,
                        opt.code,
                        opt.label,
                        "是" if opt.hasInput else "否",
                        logic_str
                    ])
                    for c in range(1, len(headers) + 1):
                        cell = ws.cell(row=row_idx, column=c)
                        cell.font = body_font
                        cell.border = thin_border
                    row_idx += 1
            else:
                ws.append([
                    q.number,
                    q_type_str,
                    q.title,
                    req_str,
                    "-",
                    "-",
                    "-",
                    logic_str
                ])
                for c in range(1, len(headers) + 1):
                    cell = ws.cell(row=row_idx, column=c)
                    cell.font = body_font
                    cell.border = thin_border
                row_idx += 1

        # 调整列宽
        ws.column_dimensions['A'].width = 8
        ws.column_dimensions['B'].width = 12
        ws.column_dimensions['C'].width = 40
        ws.column_dimensions['D'].width = 8
        ws.column_dimensions['E'].width = 10
        ws.column_dimensions['F'].width = 30
        ws.column_dimensions['G'].width = 12
        ws.column_dimensions['H'].width = 15

        output_path = cls._output_path(questionnaire, 'xlsx', owner_id)
        wb.save(output_path)
        return output_path

    @classmethod
    def export_json(cls, questionnaire: QuestionnaireData, owner_id: str | None = None) -> Path:
        """导出为标准 JSON 文件"""
        output_path = cls._output_path(questionnaire, 'json', owner_id)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(questionnaire.model_dump(), f, ensure_ascii=False, indent=2)
        return output_path

    @classmethod
    def export_sur2(cls, questionnaire: QuestionnaireData, owner_id: str | None = None) -> Path:
        """导出为 CATI 平台官方标准 SUR2 格式 (UTF-16 XML)"""
        output_path = cls._output_path(questionnaire, 'sur2', owner_id)
        sur2_bytes = export_sur2_bytes(questionnaire, allow_unresolved=True)
        output_path.write_bytes(sur2_bytes)
        return output_path
