from .base import DocumentFieldExtractor


class OspCodeExtractor(DocumentFieldExtractor):
    key = "osp_code"
    label = "Код по ВКСП"
    # Both spellings occur in scans. Keep leading zeros and the original region.
    pattern = r"\bкод\s+по\s+[ВB][КK](?:[СC]П|П[СC])\s*[:№-]?\s*([0-9]{5})\b"
