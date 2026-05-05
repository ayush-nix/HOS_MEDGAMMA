#!/usr/bin/env python3

import json
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

class PerfectFormatGenerator:
    """Document generator that replicates PERFECT formatting from source document"""
    
    def __init__(self, formatting_file_path="/app/precise_formatting_analysis.json"):
        self.formatting_data = self._load_formatting_data(formatting_file_path)
        if not self.formatting_data:
            raise ValueError("Could not load precise formatting data")
    
    def _load_formatting_data(self, file_path):
        """Load the precise formatting analysis data"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading precise formatting data: {e}")
            return None
    
    def _setup_document_with_perfect_formatting(self):
        """Create document with perfect page setup from source"""
        doc = Document()
        
        # Apply exact page margins from source
        section = doc.sections[0]
        page_setup = self.formatting_data['page_setup']
        
        section.left_margin = Inches(page_setup['left_margin'])
        section.right_margin = Inches(page_setup['right_margin'])
        section.top_margin = Inches(page_setup['top_margin'])
        section.bottom_margin = Inches(page_setup['bottom_margin'])
        
        # Set page size
        section.page_width = Inches(page_setup['page_width'])
        section.page_height = Inches(page_setup['page_height'])
        
        # Set default font to Arial 12pt
        style = doc.styles['Normal']
        style.font.name = 'Arial'
        style._element.rPr.rFonts.set(qn('w:eastAsia'), 'Arial')
        style.font.size = Pt(12)
        # Set default line spacing to 1.5 for wrapped lines within paragraphs
        style.paragraph_format.line_spacing = 1.3
        
        return doc
    
    def _create_paragraph_with_perfect_formatting(self, doc, text_parts, alignment=WD_ALIGN_PARAGRAPH.JUSTIFY, 
                                                left_indent=None, first_line_indent=None, space_after=10.0):
        """Create a paragraph with perfect formatting matching source"""
        p = doc.add_paragraph()
        p.alignment = alignment
        
        # Apply spacing
        if space_after is not None:
            p.paragraph_format.space_after = Pt(space_after)
        
        # Apply indentation
        if left_indent is not None:
            p.paragraph_format.left_indent = Inches(left_indent)
        
        if first_line_indent is not None:
            p.paragraph_format.first_line_indent = Inches(first_line_indent)
        
        # Add text parts with exact formatting
        for text, is_bold in text_parts:
            if isinstance(text, str) and text and "[ENTER MANUALLY]" in text:
                # Split text around "[ENTER MANUALLY]" to apply different formatting
                parts = text.split("[ENTER MANUALLY]")
                
                # Add text before "[ENTER MANUALLY]"
                if parts[0]:
                    self._add_text_run_with_indentation(doc, p, parts[0], is_bold, left_indent, first_line_indent)
                
                # Add "[ENTER MANUALLY]" in red and bold
                run = p.add_run("[ENTER MANUALLY]")
                run.font.name = 'Arial'
                run.font.size = Pt(12)
                run.font.bold = True
                run.font.color.rgb = RGBColor(255, 0, 0)  # Red color
                
                # Add text after "[ENTER MANUALLY]"
                if len(parts) > 1 and parts[1]:
                    self._add_text_run_with_indentation(doc, p, parts[1], is_bold, left_indent, first_line_indent)
            elif isinstance(text, str) and text and "[ENTER THROUGH AI]" in text:
                # Replace placeholder with actual AI content and make it not bold
                actual_text = text.replace("[ENTER THROUGH AI]", "").strip()
                self._add_text_run_with_indentation(doc, p, actual_text, False, left_indent, first_line_indent)
            else:
                # Regular text (special-case: make "xxxxx" red)
                if isinstance(text, str) and text == "xxxxx":
                    run = p.add_run(text)
                    run.font.name = 'Arial'
                    run.font.size = Pt(12)
                    run.font.bold = is_bold
                    run.font.color.rgb = RGBColor(255, 0, 0)
                else:
                    self._add_text_run_with_indentation(doc, p, text, is_bold, left_indent, first_line_indent)
        
        return p
    
    def _add_text_run_with_indentation(self, doc, paragraph, text, is_bold, left_indent, first_line_indent):
        """Add text run with proper indentation for multi-line text"""
        if not text:
            return

        from docx.oxml import OxmlElement
        from docx.text.paragraph import Paragraph

        lines = text.split("\n")
        for idx, line in enumerate(lines):
            if idx == 0:
                target_p = paragraph
            else:
                # Create a new paragraph right after the current one
                new_p = OxmlElement("w:p")
                paragraph._element.addnext(new_p)
                target_p = Paragraph(new_p, paragraph._parent)

                # Apply the same indentation as the current level
                if left_indent is not None:
                    target_p.paragraph_format.left_indent = Inches(left_indent)
                
                if first_line_indent is not None:
                    target_p.paragraph_format.first_line_indent = Inches(first_line_indent)
                
                # Copy other paragraph properties (spacing, alignment) from original
                target_p.alignment = paragraph.alignment
                if paragraph.paragraph_format.space_after is not None:
                    target_p.paragraph_format.space_after = paragraph.paragraph_format.space_after

            # Add the line text
            run = target_p.add_run(line)
            run.font.name = 'Arial'
            run.font.size = Pt(12)
            run.font.bold = is_bold
    
    def create_document_with_perfect_formatting(self, data):
        """Create SOC document with perfect formatting from source"""
        # Handle case where final_output might be None explicitly
        soc = data.get('final_output') or {}
        dj = soc.get("detailed_justification") or {}
        doc = self._setup_document_with_perfect_formatting()
        today = datetime.now(IST).strftime("%d %b %Y")
        
        # Title - PERFECT formatting from source (Paragraph 1)
        title_parts = [
            ("STATEMENT OF CASE FOR ", True),
            ((soc.get('heading') or '[HEADING]').upper(), True),
            (" OUT OF ", True),
            ((soc.get('grant') or '[ENTER GRANT]').upper(), True),
            (" (SER NO ", True),
            ("xxxxx", True),
            (")", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, title_parts, WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
        
        # Empty lines (2 paragraphs) - Paragraphs 2-3
        for _ in range(1):
            doc.add_paragraph()
        
        # Section 1 - Using perfect formatting
        section1_parts = [
            ("1.\t", False),
            ("Unit/Directorate/Office initiating the SoC. ", True),
            (f"{soc.get('initiating_unit', '[ENTER DETAILS]')}", False),
            (".", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section1_parts)
        
        # Section 2
        section2_parts = [
            ("2.\t", False),
            ("Name of the item(s)/ Service being Procured. ", True),
            (f"The case refers to {soc.get('item_name', '[ENTER THROUGH AI]')}", False),
            (".", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section2_parts)
        
        # Section 3
        section3_parts = [
            ("3.\t", False),
            ("Justification for procurement.", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section3_parts)
        
        # Sub-section 3.1
        subsection_a_parts = [
            ("\t3.1\t", False),
            ("Authority for procurement. ", True),
            (f"The project has been included in {soc.get('procurement_authority', '[ENTER DETAILS]')}", False),
            (".", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsection_a_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Sub-section 3.2
        subsection_b_parts = [
            ("\t3.2\t", False),
            ("Scaling. [ENTER MANUALLY].", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsection_b_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Sub-section 3.3
        subsection_c_parts = [
            ("\t3.3\t", False),
            ("If it is non scaled item, the fwg information to be provided:-", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsection_c_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Sub-sub-item 3.3.1
        subsubitem_i_parts = [
            ("\t3.3.1\t", False),
            ("Which item was serving the purpose till the date.  ", True),
            ("NA.", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsubitem_i_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # Sub-sub-item 3.3.2
        subsubitem_ii_parts = [
            ("\t3.3.2\t", False),
            ("How the present proposal will serve the purpose. ", True),
            (f"to {soc.get('broad_purpose', '[ENTER THROUGH AI]')}", False),
            (".", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsubitem_ii_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # Sub-sub-item 3.3.3
        subsubitem_iii_parts = [
            ("\t3.3.3\t", False),
            ("Whether scaling action has been initiated? ", True),
            ("NA.", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsubitem_iii_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # Sub-section 3.4
        subsection_d_parts = [
            ("\t3.4\t", False),
            ("Broad Purpose of items being Procured.", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsection_d_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Sub-sub-item 3.4.1
        subsubitem_d_i_parts = [
            ("\t3.4.1\t", False),
            (f"{soc.get('broad_purpose', '[ENTER THROUGH AI]')}.", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsubitem_d_i_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # Sub-section 3.5
        subsection_e_parts = [
            ("\t3.5\t", False),
            ("Detailed Justification from User.  ", True),
            ("Detailed justification for AI Training is as given below:-", False)

        ]
        self._create_paragraph_with_perfect_formatting(doc, subsection_e_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Detailed justification - 3.5.1 Background
        dj_i_parts = [
            ("\t3.5.1\t", False),
            ("Background. ", True),
            (f"{dj.get('background', '[ENTER THROUGH AI]')}", False),
            (".", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, dj_i_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # 3.5.2 Objectives
        dj_ii_parts = [
            ("\t3.5.2\t", False),
            ("Objectives. ", True),
            (f"{dj.get('objectives', '[ENTER THROUGH AI]')}", False),
            (".", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, dj_ii_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # 3.5.3 Scope
        dj_iii_parts = [
            ("\t3.5.3\t", False),
            ("Scope.", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, dj_iii_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # 3.5.3.1 Scope content
        if dj.get('scope'):
            dj_aa_parts = [
                ("\t3.5.3.1\t", False),
                (f"{dj.get('scope', '[ENTER THROUGH AI]')}", False)
            ]
            self._create_paragraph_with_perfect_formatting(doc, dj_aa_parts, left_indent=1.5, first_line_indent=-0.5)
        
        # 3.5.3.2 Timeline
        if dj.get('timeline'):
            dj_ab_parts = [
                ("\t3.5.3.2\t", False),
                ("Timeline. ", True),
                (f"{dj.get('timeline', '[ENTER THROUGH AI]')}", False),
                (".", True)
            ]
            self._create_paragraph_with_perfect_formatting(doc, dj_ab_parts, left_indent=1.5, first_line_indent=-0.5)
        
        # 3.5.4 Benefits Envisaged
        dj_iv_parts = [
            ("\t3.5.4\t", False),
            ("Benefits Envisaged. ", True),
            (f"The benefits of {soc.get('heading', '[ENTER THROUGH AI]')}", False),
            (" are envisaged as:-", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, dj_iv_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # 3.5.4.1 Benefits content
        dj_benefits_aa_parts = [
            ("\t3.5.4.1\t", False),
            (f"{dj.get('benefits_envisaged', '[ENTER THROUGH AI]')}", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, dj_benefits_aa_parts, left_indent=1.5, first_line_indent=-0.5)
        
        # Sub-section 3.6
        subsection_f_parts = [
            ("\t3.6\t", False),
            ("Category of Proposal. [ENTER MANUALLY].", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, subsection_f_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Sub-items 3.6.1 through 3.6.5
        sub_items = [
            "If it is a fresh purchase, how was the purpose being served till date. [ENTER MANUALLY].",
            "Why it can't be served with the upgradation of existing items. [ENTER MANUALLY].",
            "If it is a case of upgradation, the following information to be provided. [ENTER MANUALLY].",
            "If it is a case of replacement, what will be done with the items being replaced. [ENTER MANUALLY].",
            "Possibility of buy back or otherwise, along with reasons. [ENTER MANUALLY]."
        ]
        
        for i, text in enumerate(sub_items):
            subitem_parts = [
                (f"\t3.6.{i+1}\t", False),
                (text, True)
            ]
            self._create_paragraph_with_perfect_formatting(doc, subitem_parts, left_indent=1.0, first_line_indent=-0.5)
        
        # Section 4
        section4_parts = [
            ("4.\t", False),
            ("Basis for working out the Quantity. ", True),
            ("Proposal received by [ENTER MANUALLY].", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section4_parts)
        
        # Section 5
        section5_parts = [
            ("5.\t", False),
            ("Estimated Cost of Proposal. ", True),
            ("The cost of [ENTER MANUALLY].", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section5_parts)
        
        # Section 6
        section6_parts = [
            ("6.\t", False),
            ("Competent Financial Authority", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section6_parts)
        
        # Sub-sections 6.1 and 6.2
        cfa_sub1_parts = [
            ("\t6.1\t", False),
            ("The project has been included in the ", False),
            ("[ENTER MANUALLY]", True),
            (".", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, cfa_sub1_parts, left_indent=0.5, first_line_indent=-0.5)
        
        cfa_sub2_parts = [
            ("\t6.2\t", False),
            ("The CFA for the project is ", False),
            ("[ENTER MANUALLY]", True),
            (".", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, cfa_sub2_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Section 7
        section7_parts = [
            ("7.\t", False),
            ("Details of the Last Purchase.   ", True),
            ("NA", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section7_parts)
        
        # Section 8 - Funds
        section8_parts = [
            ("8.\t", False),
            ("Availability of funds :-", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section8_parts)
        
        # Fund items with exact formatting
        fund_items = [
            "Is it included in the PPP\t\t:\t[ENTER MANUALLY]",
            "If Yes, PPP Ser No.\t\t\t:\t[ENTER MANUALLY].",
            "Major Head, Minor Head\t\t:\t[ENTER MANUALLY]",
            "Code Head\t\t\t\t:\t[ENTER MANUALLY]",
            "Fund availability certificate\t\t:\t[ENTER MANUALLY]",
            "Name of the paying agency\t:\t[ENTER MANUALLY]"
        ]
        
        for i, text in enumerate(fund_items):
            fund_parts = [
                (f"\t8.{i+1}\t", False),  # 8.1, 8.2, 8.3, 8.4, 8.5, 8.6
                (text, False)
            ]
            self._create_paragraph_with_perfect_formatting(doc, fund_parts, left_indent=0.5, first_line_indent=-0.5)
        
        # Section 9
        section9_parts = [
            ("9.\t", False),
            ("Mode of Tendering\t.   ", True),
            ("On Government e-Marketplace as per Rule 149 (ii) of GFR 2017 through e-bidding (as applicable).", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, section9_parts)
        
        # Signature section with exact spacing
        for _ in range(3):
            doc.add_paragraph()
        
        # Signature lines
        sig1_parts = [
            ("Station", False),
            (": ", False),
            ("[ENTER MANUALLY]", True),
            ("\t\t\t\t\t\t\t(", False),
            ("Name", False),
            (")", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, sig1_parts, space_after=0)
        
        rank_parts = [
            ("\t\t\t\t\t\t\t\t\t\t\t", False),
            ("Rank", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, rank_parts, space_after=0)
        
        date1_parts = [
            ("Dated", False),
            ("\t: ", False),
            (today, True),
            ("\t\t\t\t\t\t\t\t", False),
            ("Appt", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, date1_parts, space_after=0)
        
        # Countersigned section
        for _ in range(3):
            doc.add_paragraph()
        
        counter_parts = [
            ("COUNTERSIGNED", True)
        ]
        self._create_paragraph_with_perfect_formatting(doc, counter_parts, WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
        
        for _ in range(2):
            doc.add_paragraph()
        
        station2_parts = [
            ("Station: ", False),
            ("[ENTER MANUALLY]", True),
            ("\t\t\t\t\t\t\t\t", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, station2_parts, left_indent=0.5, first_line_indent=-0.5, space_after=0)
        
        # Empty line
        doc.add_paragraph()
        
        # Get current date
        current_date = datetime.now(IST).strftime("%d %b %Y")
        
        date2_parts = [
            ("Dated", False),
            (" ", False),
            (": ", False),
            (current_date, True),
            ("\t\t", False)
        ]
        self._create_paragraph_with_perfect_formatting(doc, date2_parts, left_indent=0.5, first_line_indent=-0.5, space_after=0)
        
        return doc, (soc.get("heading") or "statement_of_case")