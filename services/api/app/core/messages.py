"""Arabic message catalog. Every user-facing server message must come from here (PRD 0, 7.5)."""

from typing import Final

MESSAGES: Final[dict[str, str]] = {
    "OK": "النظام يعمل.",
    "NOT_FOUND": "غير موجود.",
    "PERMISSION_DENIED": "ليس لديك صلاحية لهذا الإجراء.",
    "SESSION_EXPIRED": "انتهت الجلسة. سجّل الدخول مرة أخرى.",
    "UNEXPECTED": "حدث خطأ غير متوقع. حاول مرة أخرى، وإن تكرر تواصل مع الدعم.",
    "VALIDATION_ERROR": "تحقق من البيانات المدخلة.",
    "METHOD_NOT_ALLOWED": "هذا الإجراء غير مسموح.",
    "TOO_MANY_REQUESTS": "محاولات كثيرة. حاول بعد {minutes} دقائق.",
    "INVALID_OTP": "رمز التحقق غير صحيح.",
    "LOCKED_FIELD": "هذا الحقل مطلوب نظاميًا ولا يمكن حذفه.",
}

VALIDATION_MESSAGES: Final[dict[str, str]] = {
    "required": "هذا الحقل مطلوب.",
    "invalid": "القيمة غير صحيحة.",
    "too_long": "النص أطول من المسموح ({max} حرفًا).",
    "too_short": "النص أقصر من المسموح ({min} حرفًا).",
    "greater_than": "الرقم يجب أن يكون أكبر من {min}.",
    "greater_than_equal": "الرقم يجب أن يكون {min} أو أكثر.",
    "less_than": "الرقم يجب أن يكون أقل من {max}.",
    "less_than_equal": "الرقم يجب أن يكون {max} أو أقل.",
    "phone": "صيغة رقم الجوال غير صحيحة. مثال: 05xxxxxxxx",
    "email": "صيغة البريد غير صحيحة.",
}


def message(code: str, **params: object) -> str:
    template = MESSAGES.get(code, MESSAGES["UNEXPECTED"])
    return template.format(**params) if params else template
