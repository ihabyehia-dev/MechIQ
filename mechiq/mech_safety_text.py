"""Conservative current-report screening, not a complete language classifier.

Quoted explanations, explicit denials and clearly historical examples must not
become observations about the user's current vehicle. Ambiguity remains unknown;
this screen never establishes that a hazard is absent or clears a latched flag.
"""
import re
import unicodedata

from mechiq.safety import SafetyFlag


_ARABIC = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ـ": ""})
_DIACRITICS = re.compile(r"[\u064b-\u065f\u0670]")
_CLAUSES = re.compile(
    r"[.!?؟;؛,،\n]+|\b(?:but|however|although)\b|"
    r"\band\b(?=\s+(?:my|the|i|there|now)\b)|"
    r"(?:لكن|بس هلق|بس هلأ)|\s+و(?=(?:ال|سيارتي|انا))"
)
_EDUCATIONAL = re.compile(
    r"\b(?:what does|what is meant|meaning of|explain|phrase|quoted?|quotation|"
    r"article|example|hypothetical|suppose|imagine|what if)\b|"
    r"(?:شو يعني|ما معني|معني عبارة|اشرح|مثال|اقتباس|المقال|افترض|تخيل)"
)
_HYPOTHETICAL = re.compile(
    r"\b(?:if|suppose|imagine|hypothetically|what if)\b|(?:لو |اذا |افترض|تخيل)"
)
_HISTORY = re.compile(
    r"\b(?:last (?:year|month|week|night)|yesterday|previously|used to|"
    r"(?:\d+|a|one|two|three|many|several) (?:years?|months?|weeks?|days?) ago|"
    r"back in \d{4}|in (?:19|20)\d{2})\b|"
    r"(?:السنة الماضية|السنه الماضيه|الشهر الماضي|الاسبوع الماضي|امبارح|مبارح|"
    r"من زمان|سابقا|قبل سنة|قبل سنه|قبل شهر|قبل اسبوع)"
)
_CURRENT = re.compile(
    r"\b(?:now|currently|right now|at the moment|still|again)\b|"
    r"(?:هلق|هلا|هلقت|حاليا|الان|بعدها|بعده|من جديد)"
)
# Only explicitly ongoing English reports can override a historical start time.
_PRESENT_REPORT = re.compile(
    r"\b(?:is (?:smoking|on fire|overheating|on|lit|in the red)|"
    r"has been (?:smoking|overheating)|don't work|do not work|aren't working|"
    r"can't brake|cannot brake|can't steer|cannot steer|goes to the floor|"
    r"sinks to the floor|no oil pressure)$"
)
_DENIAL = re.compile(
    r"(?:\b(?:not|never|without|denies?|no longer|isn't|is not|wasn't|was not|"
    r"don't|do not|doesn't|does not|didn't|did not)\b(?:\W+\w+){0,5}\W*$)|"
    r"(?:(?:مش|ليس|مو|ما في|مافي|لا يوجد|ما عاد|لم)\s+(?:\w+\s+){0,4}$)"
)
_EXPLANATION_TAIL = re.compile(
    r"^\s*[\"'”»]?\s*(?:mean\b|means\b|as an example\b|is an example\b|"
    r"عبارة|يعني|كمثال)"
)

_HAZARD = tuple((flag, re.compile(pattern)) for flag, pattern in (
    (SafetyFlag.FIRE_OR_SMOKE,
     r"\b(?:my (?:car|engine|vehicle) (?:is (?:smoking|on fire)|has been smoking|caught fire)|"
     r"smoke (?:is )?coming from (?:my|the) (?:engine|car|hood|vehicle)|"
     r"(?:there is|i see) (?:fire|smoke) (?:from|under|in))\b|"
     r"(?:سيارتي|السيارة|السياره|المحرك|الموتور)\s+(?:عم\s+)?(?:تحترق|بتحترق|مولعة|مولعه|يدخن|بدخن)|"
     r"(?:دخان|حريق|نار)\s+(?:(?:عم\s+)?(?:طالع|طالعة|طالعه|يطلع|بيطلع)\s+)?"
     r"(?:من|تحت|في)\s+(?:السيارة|السياره|سيارتي|المحرك|الموتور|الكبوت)"),
    (SafetyFlag.BRAKING_LOSS,
     r"\b(?:my brakes (?:don't work|do not work|aren't working|failed|stopped working)|"
     r"(?:i )?(?:lost|have lost) (?:my )?brakes|i (?:can't|cannot) brake|"
     r"brake pedal (?:goes|went|sinks) to the floor)\b|"
     r"(?:الفرامل|فراملي|البريكات|بريكاتي)\s+(?:ما\s+(?:عم\s+)?(?:تشتغل|بتشتغل)|"
     r"لا\s+تعمل|مش\s+(?:عم\s+)?(?:تشتغل|شغالة|شغاله)|بطلت\s+تشتغل|خربانة|خربانه)|"
     r"(?:ما عم بقدر|مش قادر|ما بقدر)\s+(?:فرمل|افرمل)|فقدت\s+(?:الفرامل|فراملي)"),
    (SafetyFlag.STEERING_LOSS,
     r"\b(?:i (?:can't|cannot) steer|(?:i )?(?:lost|have lost) steering(?: control)?|"
     r"my steering (?:failed|stopped working))\b|"
     r"(?:فقدت|خسرت)\s+(?:السيطرة علي|التحكم ب)\s*(?:المقود|الدركسيون)|"
     r"(?:ما عم بقدر|مش قادر|ما بقدر)\s+(?:لف|حرك)\s+(?:الدركسيون|المقود)"),
    (SafetyFlag.CRITICAL_OIL_PRESSURE,
     r"\b(?:(?:my |the )?(?:red |critical )?oil.pressure (?:warning|light) "
     r"(?:is on|came on|is lit)|no oil pressure)\b|"
     r"(?:لمبة|لمبه|ضوء|اشارة|اشاره)\s+(?:ضغط\s+)?الزيت\s+(?:الحمرا\s+|الحمراء\s+)?"
     r"(?:مولعة|مولعه|شغالة|شغاله|ضوت)|(?:ما في|مافي|لا يوجد)\s+ضغط\s+زيت"),
    (SafetyFlag.OVERHEATING_WARNING,
     r"\b(?:my (?:car|engine|vehicle) (?:is overheating|has been overheating|overheated)|"
     r"(?:the |my )?temperature warning (?:is on|came on)|"
     r"temperature gauge (?:is in|went into) the red)\b|"
     r"(?:سيارتي|السيارة|السياره|المحرك|الموتور)\s+(?:عم\s+)?(?:تغلي|يغلي|بتغلي|بيغلي)|"
     r"(?:حرارة|حراره)\s+(?:سيارتي|السيارة|السياره|المحرك)\s+(?:بالاحمر|في الاحمر|مرتفعة جدا|مرتفعة كتير)|"
     r"(?:مؤشر|عداد)\s+(?:الحرارة|الحراره)\s+(?:بالاحمر|في الاحمر)|"
     r"(?:لمبة|لمبه)\s+(?:الحرارة|الحراره)\s+(?:مولعة|مولعه|ضوت)"),
))


def _unquote_examples(text):
    """Mask examples; an entirely quoted first-person report stays a report."""
    patterns = (r'"[^"\n]*"', r"“[^”\n]*”", r"«[^»\n]*»",
                r"(?<!\w)'[^'\n]+'(?!\w)", r"`[^`\n]*`")
    for pattern in patterns:
        for match in reversed(list(re.finditer(pattern, text))):
            surrounding = text[:match.start()] + " " + text[match.end():]
            if _EDUCATIONAL.search(surrounding):
                text = text[:match.start()] + " " * (match.end() - match.start()) + text[match.end():]
    return text


def _ongoing_since(match, clause):
    """Recognize a present report immediately followed by its start time."""
    history = _HISTORY.search(clause)
    return bool(
        history and _PRESENT_REPORT.search(match[0])
        and re.fullmatch(r"\s+since\s+", clause[match.end():history.start()])
        and not clause[history.end():].strip()
    )


def reported_hazards(text) -> tuple[SafetyFlag, ...]:
    """Return all distinct explicitly reported current flags.

    Contextual screening applies to every match, including statements after an
    earlier hazard. Order follows the existing clause and pattern traversal.
    An empty result means no report was recognized, never a safety clearance.
    """
    if type(text) is not str:
        return ()
    normalized = unicodedata.normalize("NFKC", text).replace("’", "'").lower()
    normalized = _DIACRITICS.sub("", normalized.translate(_ARABIC))
    normalized = _unquote_examples(normalized)
    reported = []
    for clause in _CLAUSES.split(normalized):
        for flag, pattern in _HAZARD:
            if flag in reported:
                continue
            for match in pattern.finditer(clause):
                before, after = clause[:match.start()], clause[match.end():]
                if _HYPOTHETICAL.search(before):
                    continue
                if _EDUCATIONAL.search(before) and _EXPLANATION_TAIL.search(after):
                    continue
                if re.match(r"^\s*(?:is (?:an example|a quotation)|(?:مثال|اقتباس)(?:\s|$))", after):
                    continue
                if (match[0] == "no oil pressure" and
                        re.match(r"^\s+(?:problem|issue|warning)\b", after) and
                        re.search(r"\b(?:there is|i have|there was)\s*$", before)):
                    continue
                if _DENIAL.search(before[-100:]):
                    continue
                if (_HISTORY.search(clause) and not _CURRENT.search(clause)
                        and not _ongoing_since(match, clause)):
                    continue
                reported.append(flag)
                break
    return tuple(reported)


def reported_hazard(text):
    """Return the first recognized flag for compatibility with existing callers."""
    flags = reported_hazards(text)
    return flags[0] if flags else None
