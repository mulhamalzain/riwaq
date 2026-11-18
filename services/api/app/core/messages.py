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
    "OTP_EXPIRED": "انتهت صلاحية رمز التحقق. اطلب رمزًا جديدًا.",
    "INVALID_CREDENTIALS": "البريد أو كلمة المرور غير صحيحة.",
    "TENANT_SUSPENDED": "تم إيقاف حساب هذا النشاط. تواصل مع الدعم.",
    "CSRF_FAILED": "تعذّر التحقق من الطلب. حدّث الصفحة وحاول مرة أخرى.",
    "UNKNOWN_PERMISSION": "صلاحية غير معروفة.",
    "SYSTEM_ROLE_LOCKED": "لا يمكن تعديل الأدوار الأساسية. أنشئ دورًا جديدًا بدلًا منه.",
    "ROLE_EXISTS": "يوجد دور بهذا الرمز.",
    "ROLE_IN_USE": "هذا الدور مستخدم لموظفين. انقلهم لدور آخر أولًا.",
    "STAFF_EXISTS": "هذا الموظف مضاف مسبقًا.",
    "EMAIL_TAKEN": "هذا البريد مستخدم في حساب آخر.",
    "LAST_OWNER": "لا يمكن تغيير دور آخر مالك للنشاط.",
    "DRAFT_CONFLICT": "عدّل شخص آخر هذه المسودة قبل قليل. حدّث الصفحة لترى آخر نسخة.",
    "CONFIG_INVALID": "لم نحفظ التغييرات. راجع الملاحظات وصحّحها.",
    "SHIFT_REQUIRED": "افتح الصندوق أولًا لتبدأ البيع.",
    "SHIFT_ALREADY_OPEN": "الصندوق مفتوح بالفعل.",
    "SHIFT_CLOSED": "هذا الصندوق مغلق.",
    "EMPTY_ORDER": "أضف منتجًا واحدًا على الأقل.",
    "PRODUCT_UNAVAILABLE": "هذا المنتج غير متاح للبيع.",
    "PAYMENT_MISMATCH": "مجموع الدفع لا يساوي الإجمالي.",
    "CASH_TENDERED_LOW": "المبلغ المدفوع نقدًا أقل من المطلوب.",
    "DISCOUNT_TOO_LARGE": "الخصم أكبر من قيمة الصنف.",
    "REFUND_TOO_MUCH": "الكمية المسترجعة أكبر من المتبقي.",
    "NO_BRANCH": "لا يوجد فرع متاح لهذا الحساب.",
    "BARCODE_TAKEN": "هذا الباركود مستخدم لمنتج آخر.",
    "INVALID_VAT": "الرقم الضريبي غير صحيح. يتكوّن من 15 رقمًا ويبدأ وينتهي بالرقم 3.",
    "INVALID_CR": "رقم السجل التجاري غير صحيح. يتكوّن من 10 أرقام.",
    "MASTER_KEY_MISSING": "إعدادات التوقيع غير مكتملة. تواصل مع الدعم.",
    "BAD_SALE_TIME": "وقت العملية غير صحيح. تحقق من ساعة الجهاز.",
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
    "integer_halalas": "المبلغ يجب أن يكون رقمًا صحيحًا بالهللة.",
    "option": "اختر قيمة من القائمة.",
    "plate_sa": "صيغة رقم اللوحة غير صحيحة. مثال: أ ب ج 1234",
    "color": "اختر لونًا صحيحًا.",
    "rating": "التقييم من 1 إلى 5.",
    "relation": "العنصر المرتبط غير موجود.",
    "unknown_field": "هذا الحقل غير موجود في الإعدادات.",
}


def message(code: str, **params: object) -> str:
    template = MESSAGES.get(code, MESSAGES["UNEXPECTED"])
    return template.format(**params) if params else template
