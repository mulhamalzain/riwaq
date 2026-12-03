"""Arabic message catalog. Every user-facing server message must come from here (PRD 0, 7.5)."""

from typing import Final

MESSAGES: Final[dict[str, str]] = {
    "OK": "النظام يعمل.",
    "NOT_FOUND": "غير موجود.",
    "ALREADY_PAID": "دُفعت هذه العملية من قبل.",
    "TABLE_SPOT_TAKEN": "في هذا المكان طاولة أخرى.",
    "TABLE_BUSY": "على هذه الطاولة طلب مفتوح. أضف إليه.",
    "TICKET_CLOSED": "هذا الطلب مغلق.",
    "CUSTOMER_REQUIRED": "اختر العميل للبيع بالآجل.",
    "CREDIT_OFF": "البيع بالآجل غير مفعّل. فعّله من المصمّم.",
    "OVER_BALANCE": "المبلغ أكبر من الرصيد المستحق.",
    "WHOLE_PIECES": "هذا المنتج يُباع بالقطعة. أدخل عددًا صحيحًا.",
    "STOCK_REASON_REQUIRED": "اكتب سبب التعديل.",
    "WASTE_REASON_REQUIRED": "اكتب سبب الهدر.",
    "STOCK_QTY_POSITIVE": "أدخل الكمية المستلمة أكبر من صفر.",
    "STOCK_QTY_ZERO": "أدخل كمية التعديل، بالزيادة أو النقص.",
    "STOCK_NOT_TRACKED": "هذا المنتج لا يُتابع مخزونه.",
    "SLOT_TAKEN": "هذا الموعد محجوز عند {provider}. اختر وقتًا آخر.",
    "LINE_DEPOSIT": "عربون: {title}",
    "LINE_REMAINING": "المتبقي: {title}",
    "SMS_READY_CAR": "سيارتك جاهزة — {shop}. رقم اللوحة: {title}.",
    "SMS_READY_ORDER": "طلبك جاهز — {shop}. رقم الطلب: {title}.",
    "LIST_NOT_EMPTY": "القائمة فيها عناصر بالفعل. عدّلها أو أضف إليها.",
    "MODULE_OFF": "وحدة الكاشير متوقفة. فعّلها من المصمّم.",
    "LOGO_INVALID": "الملف ليس صورة صالحة. اختر صورة للشعار من جهازك.",
    "IMAGE_INVALID": "الملف ليس صورة صالحة. اختر صورة من جهازك.",
    "IMAGE_TOO_BIG": "حجم الصورة أكبر من 5 ميجابايت. اختر صورة أصغر.",
    "LOGO_TOO_BIG": "حجم الصورة أكبر من 5 ميجابايت. اختر صورة أصغر.",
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
    "UNDO_EXPIRED": "انتهت مهلة التراجع. تستطيع الاستعادة من النسخ السابقة.",
    "DRAFT_PENDING": "توجد تعديلات غير منشورة في المصمّم. انشرها أو تجاهلها أولًا.",
    "AI_STALE": "تغيّرت الإعدادات بعد الاقتراح. اطلب الاقتراح مرة أخرى.",
    "AI_PRODUCT_SOLD": "لا يمكن التراجع لأن المنتج استُخدم في عملية بيع.",
    "AI_RATE": "طلبات كثيرة. حاول بعد {seconds} ثانية.",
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
    "deposit_over_total": "العربون أكبر من المبلغ.",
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


# Assistant (PRD 10.4): fixed refusal texts — never generated by a model.
AI_REFUSALS: Final[dict[str, str]] = {
    "locked_vat": (
        "لا أستطيع حذف حقل الرقم الضريبي لأنه مطلوب في فواتير هيئة الزكاة. "
        "أستطيع إخفاءه من شاشة الكاشير فقط، هل تريد ذلك؟"
    ),
    "locked": (
        "لا أستطيع حذف حقل «{label}» لأنه مطلوب في النظام. "
        "أستطيع إخفاءه من الشاشة فقط، هل تريد ذلك؟"
    ),
    "roles": "لا أستطيع تعديل الصلاحيات أو الاشتراك. تستطيع ذلك من الإعدادات.",
    "invoices": "لا أستطيع تعديل الفواتير الصادرة. تستطيع إصدار إشعار دائن من صفحة الفاتورة.",
    "unclear": "لم أفهم الطلب جيدًا. هل تقصد: {first} أو {second}؟",
    "out_of_scope": "هذا خارج ما أستطيع مساعدتك فيه داخل رِواق.",
    "product_not_found": "لم أجد منتجًا بهذا الاسم في المنتجات.",
    "negative_price": "لا يمكن أن يكون السعر أقل من صفر.",
    "no_financial": "لا تملك صلاحية عرض التقارير المالية.",
    "no_reports": "لا تملك صلاحية عرض التقارير.",
}

# Report periods and answer lines (PRD 10.2 step 7): numbers only from server functions.
REPORT_PERIODS: Final[dict[str, str]] = {
    "today": "اليوم",
    "yesterday": "أمس",
    "this_week": "هذا الأسبوع",
    "last_week": "الأسبوع الماضي",
    "this_month": "هذا الشهر",
    "last_month": "الشهر الماضي",
}

AI_REPORT: Final[dict[str, str]] = {
    "net_sales": "صافي المبيعات {label}: {amount}.",
    "orders": "عدد العمليات: {count}.",
    "refunds": "المرتجعات: {amount}.",
    "difference_up": "الفرق: أعلى بمقدار {amount}.",
    "difference_down": "الفرق: أقل بمقدار {amount}.",
    "difference_same": "الفرق: لا يوجد فرق.",
    "top_title": "الأكثر مبيعًا {label}:",
    "top_line": "{rank}. {name}: {qty} — {amount}",
    "top_empty": "لا توجد مبيعات {label}.",
    "low_title": "منتجات قاربت على النفاد:",
    "low_line": "{name}: {qty}",
    "low_empty": "لا توجد منتجات قاربت على النفاد.",
    "source_sales": "المصدر: تقرير المبيعات {label}",
    "source_compare": "المصدر: تقرير المبيعات {first} و{second}",
    "source_stock": "المصدر: تقرير المخزون {label}",
}

AI_STATUS: Final[dict[str, str]] = {
    "disabled": "المساعد غير مفعّل حاليًا.",
    "busy": "المساعد مشغول حاليًا. حاول بعد دقيقة.",
    "failed": "تعذّر تجهيز الاقتراح. حاول مرة أخرى.",
    "unclear": "لم أفهم الطلب جيدًا. حاول بصياغة أبسط.",
    "take_me_there": "خذني إلى هناك",
    "applied": "تم التطبيق",
    "unavailable": "هذه الميزة ستتوفر بعد تفعيل وحدة العروض والولاء.",
    "quota": "انتهت تعديلات المساعد لهذا اليوم. تستطيع التعديل يدويًا من المصمّم في أي وقت.",
    "remaining": "المتبقي اليوم: {n} من {limit}",
    "modules_title": "الوحدات المفعّلة",
    "menu_title": "القائمة الجانبية",
}

# Assistant preview card lines (PRD 10.2 step 4): server templates, not model text.
AI_PREVIEW: Final[dict[str, str]] = {
    "title": "سأقوم بما يلي:",
    "add_field": "إضافة حقل «{label}» من نوع «{type}» إلى «{entity}».",
    "rename_field": "تغيير اسم الحقل «{old}» إلى «{new}».",
    "require_field": "جعل الحقل «{label}» إجباريًا.",
    "optional_field": "جعل الحقل «{label}» اختياريًا.",
    "help_field": "تعديل وصف الحقل «{label}».",
    "options_field": "تعديل خيارات الحقل «{label}».",
    "show_field": "إظهار الحقل «{label}» في «{entity}».",
    "hide_field": "إخفاء الحقل «{label}» من «{entity}».",
    "remove_field": "حذف الحقل «{label}» من «{entity}». يبقى في سلة المحذوفات 30 يومًا.",
    "reorder_nav": "إعادة ترتيب القائمة الجانبية.",
    "reorder_fields": "إعادة ترتيب الحقول في شاشة «{view}».",
    "add_view": "إضافة شاشة «{label}».",
    "rename_view": "تغيير اسم الشاشة «{old}» إلى «{new}».",
    "columns_view": "تعديل الأعمدة في شاشة «{view}».",
    "remove_view": "حذف الشاشة «{label}». تبقى في سلة المحذوفات 30 يومًا.",
    "add_entity": "إنشاء قائمة جديدة «{label}» مع شاشة عرض وشاشة إدخال.",
    "enable_module": "تفعيل وحدة «{module}».",
    "disable_module": "إيقاف وحدة «{module}».",
    "update_label": "تغيير التسمية «{old}» إلى «{new}».",
    "nav_show": "إظهار «{view}» في القائمة الجانبية.",
    "nav_hide": "إخفاء «{view}» من القائمة الجانبية.",
    "create_product": "إضافة {noun} «{name}» بسعر {price} في قسم «{category}».",
    "create_product_plain": "إضافة {noun} «{name}» بسعر {price}.",
    "update_price": "تغيير سعر «{name}» من {old} إلى {new}.",
}

FIELD_TYPE_LABELS: Final[dict[str, str]] = {
    "short_text": "نص قصير",
    "long_text": "نص طويل",
    "number": "رقم",
    "money": "مبلغ",
    "percent": "نسبة",
    "date": "تاريخ",
    "time": "وقت",
    "datetime": "تاريخ ووقت",
    "select": "اختيار من قائمة",
    "multiselect": "اختيار متعدد",
    "boolean": "نعم/لا",
    "image": "صورة",
    "file": "ملف",
    "phone": "رقم جوال",
    "email": "بريد إلكتروني",
    "location": "موقع على الخريطة",
    "relation": "ربط بعنصر آخر",
    "signature": "توقيع",
    "rating": "تقييم بالنجوم",
    "color": "لون",
    "plate_sa": "رقم لوحة سيارة",
    "measurements": "مقاسات",
}

MODULE_LABELS: Final[dict[str, str]] = {
    "pos": "الكاشير",
    "catalog": "المنتجات",
    "inventory": "المخزون",
    "recipes": "الوصفات",
    "kds": "شاشة المطبخ",
    "tables": "الطاولات",
    "reservations": "الحجوزات",
    "appointments": "المواعيد",
    "work_orders": "أوامر العمل",
    "queue": "الطابور",
    "loyalty": "الولاء",
    "gift_cards": "بطاقات الهدايا",
    "storefront": "المتجر الإلكتروني",
    "delivery": "التوصيل",
    "weighing": "البيع بالوزن",
    "expiry": "تواريخ الصلاحية",
    "serials": "الأرقام التسلسلية",
    "rentals": "التأجير",
    "memberships": "الاشتراكات",
    "quotations": "عروض الأسعار",
    "credit_ledger": "دفتر الآجل",
    "purchasing": "المشتريات",
    "production": "الإنتاج",
}


def message(code: str, **params: object) -> str:
    template = MESSAGES.get(code, MESSAGES["UNEXPECTED"])
    return template.format(**params) if params else template


# Payment method names shown to people (invoices list).
PAYMENT_LABELS: Final[dict[str, str]] = {
    "cash": "نقدًا",
    "card": "مدى أو بطاقة",
    "transfer": "تحويل",
    "credit": "آجل",
}
