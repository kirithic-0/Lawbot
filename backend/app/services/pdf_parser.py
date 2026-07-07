"""
Legal PDF Parser Service

This service parses structured Indian Bare Acts from PDF documents into clean,
machine-readable sections with chapter, page, and footnote filtering.

Revision 2: Stronger footnote filtering, robust act-name extraction, better
section-title validation, and protection against footnote-only section bodies.
"""

import re
from pathlib import Path
from typing import List, Dict, Set, Optional, Tuple
import fitz  # PyMuPDF


# ---------------------------------------------------------------------------
# Filename → canonical Act title mapping (fixes corrupted name extraction)
# ---------------------------------------------------------------------------
FILENAME_TO_ACT_NAME: Dict[str, str] = {
    "Central_Educational_Institutions_Reservation_in_Admission_Act_2006":
        "THE CENTRAL EDUCATIONAL INSTITUTIONS (RESERVATION IN ADMISSION) ACT, 2006",
    "Central_Educational_Institutions_Reservation_in_Teachers_Cadre_Act_2019":
        "THE CENTRAL EDUCATIONAL INSTITUTIONS (RESERVATION IN TEACHERS' CADRE) ACT, 2019",
    "Right_of_Children_to_Free_and_Compulsory_Education_Act_2009":
        "THE RIGHT OF CHILDREN TO FREE AND COMPULSORY EDUCATION ACT, 2009",
    "Advocates_Act_1961":
        "THE ADVOCATES ACT, 1961",
    "All_India_Council_for_Technical_Education_Act_1987":
        "THE ALL INDIA COUNCIL FOR TECHNICAL EDUCATION ACT, 1987",
    "Chartered_Accountants_Act_1949":
        "THE CHARTERED ACCOUNTANTS ACT, 1949",
    "Company_Secretaries_Act_1980":
        "THE COMPANY SECRETARIES ACT, 1980",
    "Cost_and_Works_Accountants_Act_1959":
        "THE COST ACCOUNTANTS ACT, 1959",
    "Digital_Personal_Data_Protection_Act_2023":
        "THE DIGITAL PERSONAL DATA PROTECTION ACT, 2023",
    "Information_Technology_Act_2000":
        "THE INFORMATION TECHNOLOGY ACT, 2000",
    "Juvenile_Justice_Care_and_Protection_of_Children_Act_2015":
        "THE JUVENILE JUSTICE (CARE AND PROTECTION OF CHILDREN) ACT, 2015",
    "National_Commission_for_Homoeopathy_Act_2020":
        "THE NATIONAL COMMISSION FOR HOMOEOPATHY ACT, 2020",
    "National_Commission_for_Indian_System_of_Medicine_Act_2020":
        "THE NATIONAL COMMISSION FOR INDIAN SYSTEM OF MEDICINE ACT, 2020",
    "National_Council_for_Teacher_Education_Act_1993":
        "THE NATIONAL COUNCIL FOR TEACHER EDUCATION ACT, 1993",
    "National_Medical_Commission_Act_2019":
        "THE NATIONAL MEDICAL COMMISSION ACT, 2019",
    "Protection_of_Children_from_Sexual_Offences_Act_2012":
        "THE PROTECTION OF CHILDREN FROM SEXUAL OFFENCES ACT, 2012",
    "Rights_of_Persons_with_Disabilities_Act_2016":
        "THE RIGHTS OF PERSONS WITH DISABILITIES ACT, 2016",
    "University_Grants_Commission_Act_1956":
        "THE UNIVERSITY GRANTS COMMISSION ACT, 1956",
}

# ---------------------------------------------------------------------------
# Footnote detection patterns
# ---------------------------------------------------------------------------

# Matches lines that are pure amendment/insertion footnotes:
#   "3. Ins. by s. 3, ibid. (w.e.f. 16-08-2019)."
#   "1[Short title"  → not a footnote (has real content)
#   "w.e.f. 1-8-2012"
_FOOTNOTE_LINE_PAT = re.compile(
    r'^\s*\d{1,3}[\[\.]?\s*('
    r'Ins\.\s+by|'
    r'Subs\.\s+by|'
    r'Omitted\s+by|'
    r'omitted\s+by|'
    r'w\.e\.f\.|'
    r'ibid\.|'
    r'vide\s+notification|'
    r'see\s+Gazette|'
    r'Gazette\s+of\s+India|'
    r'Part\s+II,\s+sec\.'
    r')',
    re.IGNORECASE
)

# Matches section-title strings that are actually footnote text
_FOOTNOTE_TITLE_PAT = re.compile(
    r'(Ins\.\s+by|Subs\.\s+by|Omitted\s+by|w\.e\.f\.|ibid\.|vide\s+notification)',
    re.IGNORECASE
)


def _is_footnote_line(line: str) -> bool:
    """Return True if the line is a footnote/amendment reference, not real legal text."""
    return bool(_FOOTNOTE_LINE_PAT.match(line))


def _is_footnote_title(title: str) -> bool:
    """Return True if a section title string looks like a footnote reference."""
    return bool(_FOOTNOTE_TITLE_PAT.search(title))


class LegalPDFParser:
    """Parser for structured Indian Bare Act PDFs."""

    def __init__(self, pdf_path: Path):
        self.pdf_path = pdf_path
        self.doc = fitz.open(pdf_path)
        self.act_name = self._extract_act_name()

    def _extract_act_name(self) -> str:
        """
        Extract the official Act title from the filename map first (most reliable),
        then fall back to scanning the first page for the longest line containing 'ACT'.
        """
        # 1. Try filename map — most reliable, avoids PDF layout quirks
        stem = self.pdf_path.stem
        if stem in FILENAME_TO_ACT_NAME:
            return FILENAME_TO_ACT_NAME[stem]

        # 2. Scan first 2 pages for the best "ACT" line
        fallback = self.pdf_path.stem.replace('_', ' ')
        try:
            candidates = []
            for page_num in range(min(2, self.doc.page_count)):
                text = self.doc[page_num].get_text()
                lines = [l.strip() for l in text.split('\n') if l.strip()]
                for line in lines:
                    # Must contain "ACT" and be reasonably long
                    if "ACT" in line.upper() and len(line) > 20:
                        # Exclude lines that are clearly not a title
                        if not _is_footnote_line(line):
                            candidates.append(line)

            if candidates:
                # Prefer the longest candidate (most complete title)
                return max(candidates, key=len)

        except Exception:
            pass

        return fallback

    def parse_toc(self) -> Tuple[Set[str], Dict[str, str]]:
        """
        Parse the ARRANGEMENT OF SECTIONS (Table of Contents) at the beginning of the PDF.
        Returns a set of valid section numbers and a dictionary mapping section numbers to titles.
        """
        valid_sections: Set[str] = set()
        section_titles: Dict[str, str] = {}

        # TOC is typically in the first 4 pages
        toc_text = ""
        for page_num in range(min(5, self.doc.page_count)):
            toc_text += self.doc[page_num].get_text()

        toc_pat = re.compile(r'^\s*(\d+[A-Z]?)\.\s+([^\n]+)$', re.MULTILINE)

        for line in toc_text.split('\n'):
            m = toc_pat.match(line.strip())
            if m:
                sec_num = m.group(1)
                sec_title = m.group(2).strip()
                # Filter out noise lines
                if "SECTIONS" not in sec_num.upper() and len(sec_title) > 3:
                    # Reject if the title itself looks like a footnote
                    if not _is_footnote_title(sec_title):
                        valid_sections.add(sec_num)
                        section_titles[sec_num] = sec_title

        return valid_sections, section_titles

    def parse_body_sections(
        self,
        valid_sections: Set[str],
        section_titles: Dict[str, str]
    ) -> List[Dict]:
        """
        Parse the body of the Act, extracting full section texts, page numbers,
        and chapter metadata while filtering out footnotes.
        """
        sections: Dict[str, Dict] = {}
        current_chapter = "CHAPTER I"
        current_chapter_title = "PRELIMINARY"
        current_section: Optional[str] = None
        body_started = False

        chapter_pat = re.compile(r'^\s*CHAPTER\s+([IVXLCDM]+)\s*$', re.IGNORECASE)

        for page_num in range(self.doc.page_count):
            page = self.doc[page_num]
            text = page.get_text()

            # Skip pages that are entirely T.O.C. layouts
            normalized_text = " ".join(text.split())
            if "ARRANGEMENT OF SECTIONS" in normalized_text.upper():
                continue

            lines = text.split('\n')
            i = 0
            while i < len(lines):
                line = lines[i].strip()
                if not line:
                    i += 1
                    continue

                # Skip standalone page numbers
                if line.isdigit():
                    i += 1
                    continue

                # Skip pure footnote lines immediately
                if _is_footnote_line(line):
                    i += 1
                    continue

                # Detect Chapter transitions
                chap_m = chapter_pat.match(line)
                if chap_m:
                    current_chapter = line.upper().strip()
                    # Look ahead for the chapter title on the next non-empty line
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines):
                        next_line = lines[j].strip()
                        # Accept as chapter title if it's all caps and not a section number
                        if next_line and not next_line[0].isdigit():
                            current_chapter_title = next_line.upper()
                            i = j + 1
                            continue
                    i += 1
                    continue

                # Detect Section starts
                if '.' in line:
                    parts = line.split('.', 1)
                    raw_candidate = parts[0].strip()

                    # Clean footnote brackets like "3[" or "12[" merged into section number
                    clean_candidate = re.sub(r'^\d+\[', '', raw_candidate)
                    clean_candidate = re.sub(r'[^0-9A-Z]', '', clean_candidate.upper())

                    # Match candidate against TOC list
                    matched_sec: Optional[str] = None
                    if clean_candidate in valid_sections:
                        matched_sec = clean_candidate
                    else:
                        for v in valid_sections:
                            if clean_candidate.endswith(v) and len(clean_candidate) <= len(v) + 2:
                                prefix = clean_candidate[:-len(v)]
                                if not prefix or prefix.isdigit():
                                    matched_sec = v
                                    break

                    if matched_sec:
                        # Detect start of Act body
                        if not body_started:
                            if matched_sec == '1' and 'title' in line.lower():
                                body_started = True
                            else:
                                i += 1
                                continue

                        # Only start a new section if we haven't seen this one yet
                        if matched_sec not in sections:
                            # Get section title from TOC (authoritative) — never from footnote
                            raw_title = section_titles.get(matched_sec, "")
                            if not raw_title or _is_footnote_title(raw_title):
                                # Derive from the line after the section number dot
                                derived = parts[1].strip() if len(parts) > 1 else ""
                                # Use derived title only if it doesn't look like a footnote
                                if derived and not _is_footnote_title(derived):
                                    # Take up to the em-dash or first sentence end
                                    derived = re.split(r'[—\u2014]', derived)[0].strip()
                                    raw_title = derived if len(derived) > 3 else f"Section {matched_sec}"
                                else:
                                    raw_title = f"Section {matched_sec}"

                            current_section = matched_sec
                            sections[current_section] = {
                                "act": self.act_name,
                                "section": current_section,
                                "section_title": raw_title,
                                "chapter": current_chapter,
                                "chapter_title": current_chapter_title,
                                "page": page_num + 1,
                                "text_parts": [line]
                            }
                            i += 1
                            continue

                # Append text to the current active section
                if body_started and current_section and current_section in sections:
                    # Additional footnote guard on body lines
                    if not _is_footnote_line(line):
                        sections[current_section]["text_parts"].append(line)

                i += 1

        # Flatten text_parts into text strings
        output_sections = []

        def sort_key(x: str):
            parts = re.split(r'(\d+)', x)
            return [int(p) if p.isdigit() else p for p in parts if p]

        for sec_num in sorted(sections.keys(), key=sort_key):
            sec = sections[sec_num]
            text_parts = sec.pop("text_parts")
            full_text = " ".join(text_parts)

            # Skip sections whose entire body is just a footnote reference
            # (real sections should have at least 30 meaningful words)
            word_count = len(full_text.split())
            if word_count < 15:
                continue

            sec["text"] = full_text
            output_sections.append(sec)

        return output_sections

    def parse(self) -> List[Dict]:
        """Run the complete parsing workflow."""
        valid_sections, section_titles = self.parse_toc()
        # Fallback if T.O.C is not parsed properly
        if not valid_sections:
            valid_sections = {str(i) for i in range(1, 200)}
        return self.parse_body_sections(valid_sections, section_titles)


# Simple type definition support
from typing import Tuple
