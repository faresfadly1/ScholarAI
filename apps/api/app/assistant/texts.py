"""Wording of the assistant in English, Arabic and Turkish.

Only sentence frames and the labels of the hand-verified catalog are translated. Text quoted from an
official page always stays in its original language.
"""

from __future__ import annotations

from datetime import date

MONTHS = {
    "en": "January February March April May June July August September October November December",
    "tr": "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık",
    "ar": "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر",
}


def day(value: date, lang: str) -> str:
    return f"{value.day} {MONTHS[lang].split()[value.month - 1]} {value.year}"


LEVEL = {
    "bachelor": ("bachelor's", "البكالوريوس", "lisans"),
    "master": ("master's", "الماجستير", "yüksek lisans"),
    "doctoral": ("PhD", "الدكتوراه", "doktora"),
    "research": ("research programme", "البرنامج البحثي", "araştırma programı"),
}
FUNDING = {
    "full": ("fully funded", "تمويل كامل", "tam burslu"),
    "partial": ("partly funded", "تمويل جزئي", "kısmi burslu"),
    "unknown": ("funding not stated", "التمويل غير مذكور", "burs desteği belirtilmemiş"),
}
PERIOD = {
    "month": ("per month", "شهريًا", "aylık"),
    "year": ("per year", "سنويًا", "yıllık"),
    "semester": ("per semester", "لكل فصل دراسي", "dönemlik"),
    "duration": ("for the whole scholarship", "طوال مدة المنحة", "burs süresi boyunca"),
}
STATUS = {
    "met": ("Met", "مستوفى", "Karşılanıyor"),
    "not_met": ("Not met", "غير مستوفى", "Karşılanmıyor"),
    "unknown": ("Not known yet", "غير معروف بعد", "Henüz bilinmiyor"),
}
MISSING = {
    "date of birth": ("date of birth", "تاريخ الميلاد", "doğum tarihi"),
    "nationality": ("nationality", "الجنسية", "uyruk"),
    "graduation date": ("graduation date", "تاريخ التخرج", "mezuniyet tarihi"),
    "cumulative GPA and its scale": (
        "GPA and its scale",
        "المعدل التراكمي ومقياسه",
        "not ortalaması ve ölçeği",
    ),
    "highest completed or expected degree": (
        "highest degree",
        "أعلى درجة علمية",
        "en yüksek derece",
    ),
}
# Labels of the verified catalog: (Arabic, Turkish)
LABELS = {
    "Citizenship of an NIIED designated country": (
        "جنسية إحدى الدول التي تحددها NIIED",
        "NIIED'in belirlediği ülkelerden birinin vatandaşı olmak",
    ),
    "No Korean or dual Korean citizenship (applicant or parent)": (
        "ألا يحمل المتقدم أو أحد والديه الجنسية الكورية (ولو كجنسية مزدوجة)",
        "Başvuranın veya ebeveynlerinin Kore vatandaşlığı (çifte vatandaşlık dahil) olmaması",
    ),
    "Master's programme requires a bachelor's degree": (
        "الماجستير يتطلب درجة البكالوريوس",
        "Yüksek lisans için lisans derecesi gerekir",
    ),
    "Doctoral programme requires a master's degree": (
        "الدكتوراه تتطلب درجة الماجستير",
        "Doktora için yüksek lisans derecesi gerekir",
    ),
    "Degree obtained or expected by 31 July 2026": (
        "الحصول على الدرجة أو توقع التخرج قبل 31 يوليو 2026",
        "Derecenin en geç 31 Temmuz 2026'ya kadar alınması",
    ),
    "CGPA at least 2.64 on a 4.0 scale": (
        "معدل تراكمي 2.64 على الأقل من 4.0",
        "4.0 üzerinden en az 2.64 not ortalaması",
    ),
    "CGPA at least 2.80 on a 4.3 scale": (
        "معدل تراكمي 2.80 على الأقل من 4.3",
        "4.3 üzerinden en az 2.80 not ortalaması",
    ),
    "CGPA at least 2.91 on a 4.5 scale": (
        "معدل تراكمي 2.91 على الأقل من 4.5",
        "4.5 üzerinden en az 2.91 not ortalaması",
    ),
    "CGPA at least 3.23 on a 5.0 scale": (
        "معدل تراكمي 3.23 على الأقل من 5.0",
        "5.0 üzerinden en az 3.23 not ortalaması",
    ),
    "Or score percentile of at least 80% (100-point scale) / top 20% of class": (
        "أو نسبة 80% على الأقل من 100، أو ضمن أفضل 20% من الدفعة",
        "Ya da 100 üzerinden en az %80 veya sınıfın ilk %20'si",
    ),
    "Under 40 years of age (born after 1 September 1986)": (
        "أقل من 40 عامًا (مواليد ما بعد 1 سبتمبر 1986)",
        "40 yaşından küçük olmak (1 Eylül 1986'dan sonra doğmuş)",
    ),
    "TOPIK not required to apply; TOPIK/TOEFL/IELTS scores earn extra points": (
        "شهادة TOPIK ليست شرطًا للتقديم، ودرجات TOPIK أو TOEFL أو IELTS تمنح نقاطًا إضافية",
        "Başvuru için TOPIK zorunlu değildir; TOPIK/TOEFL/IELTS puanları ek puan kazandırır",
    ),
    "Academic transcript with CGPA or ranking information": (
        "كشف درجات يوضح المعدل التراكمي أو الترتيب",
        "Not ortalamasını veya sıralamayı gösteren transkript",
    ),
    "Recommendation letter dated within one year of the deadline": (
        "خطاب توصية مؤرخ خلال سنة من الموعد النهائي",
        "Son başvuru tarihinden önceki bir yıl içinde yazılmış tavsiye mektubu",
    ),
    "Embassy track application window (KST)": (
        "فترة التقديم عن طريق السفارة (بتوقيت كوريا)",
        "Büyükelçilik yolu başvuru dönemi (Kore saati)",
    ),
    "Good mental and physical health": (
        "صحة بدنية ونفسية جيدة",
        "Bedensel ve ruhsal sağlığın iyi olması",
    ),
    "Citizen of the Sending Partner country (e.g. Türkiye)": (
        "جنسية إحدى الدول الشريكة المرسِلة (مثل تركيا)",
        "Gönderen ortak ülkelerden birinin vatandaşı olmak (örneğin Türkiye)",
    ),
    "Must be nominated by the Sending Partner": (
        "ترشيح من الجهة الشريكة في بلدك",
        "Ülkenizdeki gönderen ortak kurum tarafından aday gösterilmek",
    ),
    "At least 18 years old by 31 August 2026 (except Dance programmes)": (
        "ألا يقل العمر عن 18 عامًا في 31 أغسطس 2026 (باستثناء برامج الرقص)",
        "31 Ağustos 2026'da en az 18 yaşında olmak (dans programları hariç)",
    ),
    "Meet the minimum language criteria of the chosen host institution": (
        "استيفاء الحد الأدنى لشروط اللغة في الجامعة المختارة",
        "Seçilen üniversitenin asgari dil şartını karşılamak",
    ),
    "Motivation letter (minimum 1 page)": (
        "خطاب دافع (صفحة واحدة على الأقل، minimum 1 page)",
        "Motivasyon mektubu (en az 1 sayfa)",
    ),
    "Online application deadline": ("الموعد النهائي للتقديم الإلكتروني", "Çevrimiçi son başvuru"),
    "Proof of language proficiency": ("إثبات إجادة اللغة", "Dil yeterlilik belgesi"),
    "Application deadline": ("الموعد النهائي", "Son başvuru tarihi"),
    "Only current scholarship holders are eligible": (
        "التقديم متاح لأصحاب المنحة الحاليين فقط",
        "Yalnızca mevcut bursiyerler başvurabilir",
    ),
    "Round-trip airfare": ("تذكرة طيران ذهابًا وعودة", "Gidiş dönüş uçak bileti"),
    "Tuition": ("الرسوم الدراسية", "Öğrenim ücreti"),
    "Korean language training fees": ("رسوم دورة اللغة الكورية", "Korece dil eğitimi ücreti"),
    "Monthly allowance — Korean language programme": (
        "بدل المعيشة أثناء دورة اللغة الكورية",
        "Korece dil programı süresince yaşam desteği",
    ),
    "Monthly allowance — degree programme": (
        "بدل المعيشة أثناء الدراسة",
        "Eğitim süresince yaşam desteği",
    ),
    "Monthly allowance — research programme": (
        "بدل المعيشة للبرنامج البحثي",
        "Araştırma programı yaşam desteği",
    ),
    "Tuition-free education": ("إعفاء من الرسوم الدراسية", "Öğrenim ücretinden muafiyet"),
    "Monthly stipend (bachelor's/master's/non-degree)": (
        "الراتب الشهري (بكالوريوس وماجستير)",
        "Aylık burs (lisans ve yüksek lisans)",
    ),
    "Accommodation contribution": ("بدل السكن", "Konaklama desteği"),
    "Supplementary medical insurance": ("تأمين صحي تكميلي", "Tamamlayıcı sağlık sigortası"),
    "Monthly stipend — first phase (4 semesters)": (
        "الراتب الشهري في المرحلة الأولى (4 فصول)",
        "Birinci aşama aylık burs (4 dönem)",
    ),
    "Monthly stipend — second phase (4 semesters)": (
        "الراتب الشهري في المرحلة الثانية (4 فصول)",
        "İkinci aşama aylık burs (4 dönem)",
    ),
    "Monthly stipend": ("الراتب الشهري", "Aylık burs"),
    "Medical insurance": ("تأمين صحي", "Sağlık sigortası"),
}
# The official table lists yearly totals for the Korean living allowance.
LABELS_EN = {
    "Monthly allowance — Korean language programme": "Living allowance during the Korean language year",
    "Monthly allowance — degree programme": "Living allowance during the degree",
    "Monthly allowance — research programme": "Living allowance for the research programme",
}

TOPIC = {
    "deadline": ("the deadline", "الموعد النهائي", "son başvuru tarihi"),
    "stipend": ("the monthly payment", "الراتب", "aylık ödeme"),
    "living": ("support for living costs", "تغطية تكاليف المعيشة", "yaşam gideri desteği"),
    "tuition": ("tuition fees", "الرسوم الدراسية", "öğrenim ücreti"),
    "housing": ("housing", "السكن", "konaklama"),
    "insurance": ("insurance", "التأمين", "sigorta"),
    "travel": ("travel costs", "تكاليف السفر", "seyahat masrafı"),
    "training": ("language courses", "دورات اللغة", "dil kursu"),
    "gpa": ("a minimum grade", "الحد الأدنى للمعدل", "en düşük not ortalaması"),
    "age": ("an age limit", "حد العمر", "yaş sınırı"),
    "language": ("a language test score", "درجة اختبار اللغة", "dil sınavı puanı"),
    "nationality": ("eligible nationalities", "الجنسيات المؤهلة", "uygun uyruklar"),
    "nomination": ("a nomination rule", "شرط الترشيح", "aday gösterilme şartı"),
    "documents": ("the required documents", "المستندات المطلوبة", "gerekli belgeler"),
    "duration": ("the duration", "المدة", "süre"),
    "experience": ("work experience", "الخبرة العملية", "iş deneyimi"),
    "family": ("support for family members", "دعم أفراد الأسرة", "aile üyeleri için destek"),
    "supervisor": ("a rule about supervisors", "شرط المشرف", "danışman şartı"),
    "degree": ("the previous degree needed", "الشهادة السابقة المطلوبة", "gereken önceki derece"),
    "funding": ("what it covers", "ما تغطيه المنحة", "neleri karşıladığı"),
    "eligibility": ("the eligibility rules", "شروط الأهلية", "uygunluk şartları"),
}

DOCUMENT = {
    "form": ("Online application form", "نموذج الطلب الإلكتروني", "Çevrim içi başvuru formu"),
    "photo": ("Recent photo", "صورة شخصية حديثة", "Yakın tarihli fotoğraf"),
    "motivation": ("Motivation letter", "خطاب الدافع", "Motivasyon mektubu"),
    "personal": ("Personal statement", "بيان شخصي", "Kişisel beyan"),
    "plan": ("Study or research plan", "خطة الدراسة أو البحث", "Çalışma veya araştırma planı"),
    "recommendation": ("Letter of recommendation", "خطاب توصية", "Tavsiye mektubu"),
    "language": ("Proof of language level", "إثبات مستوى اللغة", "Dil yeterlilik belgesi"),
    "degree": ("Degree or school certificate", "شهادة التخرج أو المدرسة", "Diploma veya okul belgesi"),
    "transcript": ("Transcript of records", "كشف الدرجات", "Transkript"),
    "supervisor": ("Statement by your supervisor", "إفادة من المشرف", "Danışman beyanı"),
    "justification": ("Letter of justification from your supervisor", "خطاب تبرير من المشرف", "Danışmandan gerekçe mektubu"),
    "citizenship": ("Proof of citizenship and family relationship", "إثبات الجنسية وصلة القرابة", "Vatandaşlık ve aile bağı belgesi"),
    "agreement": ("Signed applicant agreement", "تعهد المتقدم الموقّع", "İmzalı aday sözleşmesi"),
    "consent": ("Consent to use personal information", "الموافقة على استخدام البيانات الشخصية", "Kişisel veri onayı"),
    "statement": ("Statement for Application, accepted online", "إقرار الطلب عبر النظام", "Sistemde onaylanan başvuru beyanı"),
    "medical": ("Medical certificate or assessment", "شهادة أو تقييم طبي", "Sağlık belgesi"),
    "passport": ("Copy of passport or ID", "نسخة من جواز السفر أو الهوية", "Pasaport veya kimlik kopyası"),
}  # fmt: skip

T: dict[str, tuple[str, str, str]] = {
    "optional": ("optional", "اختياري", "isteğe bağlı"),
    "documents_check": (
        "Some of these apply only to certain applicants or stages. Check the official call for the exact form of each one.",
        "بعض هذه المستندات مطلوب من فئات أو مراحل معينة فقط. راجع الإعلان الرسمي لمعرفة الصيغة المطلوبة لكل منها.",
        "Bunların bazıları yalnızca belirli adaylar veya aşamalar için geçerlidir. Her birinin istenen biçimi için resmî çağrıya bakın.",
    ),
    # values the student wrote, compared with the published rule
    "grade_not": (
        "Your {own} is **below** the published minimum of **{rule}** {cite}. This rule is **not met**.",
        "معدلك {own} **أقل** من الحد الأدنى المنشور **{rule}** {cite}. هذا الشرط **غير مستوفى**.",
        "{own} ortalamanız, yayımlanan **{rule}** alt sınırının **altında** {cite}. Bu şart **karşılanmıyor**.",
    ),
    "grade_met": (
        "Your {own} **meets** the published minimum of **{rule}** {cite}. It is only one of the rules.",
        "معدلك {own} **يستوفي** الحد الأدنى المنشور **{rule}** {cite}. هذا شرط واحد فقط من الشروط.",
        "{own} ortalamanız, yayımlanan **{rule}** alt sınırını **karşılıyor** {cite}. Bu, şartlardan yalnızca biri.",
    ),
    "grade_scale": (
        "I need the scale of your {own} (for example 4.0 or 5.0) to compare it. The published minimums are:",
        "أحتاج إلى معرفة مقياس معدلك {own} (مثل 4.0 أو 5.0) لمقارنته. الحدود الدنيا المنشورة هي:",
        "{own} ortalamanızı karşılaştırmak için ölçeğini bilmem gerekiyor (örneğin 4.0 veya 5.0). Yayımlanan alt sınırlar:",
    ),
    "grade_no_scale": (
        "The call gives no minimum for a {scale}-point scale, and I do not convert grades myself. Ask your university for an official conversion. The published minimums are:",
        "لا يذكر الإعلان حدًا أدنى لمقياس {scale}، ولا أحوّل المعدلات بنفسي. اطلب تحويلًا رسميًا من جامعتك. الحدود الدنيا المنشورة هي:",
        "Çağrıda {scale} üzerinden bir alt sınır yok ve notları kendim dönüştürmem. Üniversitenizden resmî dönüşüm isteyin. Yayımlanan alt sınırlar:",
    ),
    "age_not": (
        "At {own} you are **over the published age limit** {cite}, so this rule is **not met**:",
        "عمرك {own} **أكبر من حد العمر المنشور** {cite}، لذلك هذا الشرط **غير مستوفى**:",
        "{own} yaşında, **yayımlanan yaş sınırının üzerindesiniz** {cite}; bu şart **karşılanmıyor**:",
    ),
    "age_young": (
        "At {own} you are **below the published minimum age** {cite}, so this rule is **not met**:",
        "عمرك {own} **أقل من الحد الأدنى المنشور للعمر** {cite}، لذلك هذا الشرط **غير مستوفى**:",
        "{own} yaşında, **yayımlanan en düşük yaşın altındasınız** {cite}; bu şart **karşılanmıyor**:",
    ),
    "age_met": (
        "At {own} you are **within the published age limit** {cite}:",
        "عمرك {own} **ضمن حد العمر المنشور** {cite}:",
        "{own} yaşında, **yayımlanan yaş sınırı içindesiniz** {cite}:",
    ),
    "age_edge": (
        "At {own} you are close to the age limit {cite}. It depends on your exact date of birth:",
        "عمرك {own} قريب من حد العمر {cite}، والنتيجة تعتمد على تاريخ ميلادك بالضبط:",
        "{own} yaşında, yaş sınırına yakınsınız {cite}. Sonuç tam doğum tarihinize bağlı:",
    ),
    "premise_wrong": (
        "The official source does **not** confirm {claim}. It says:",
        "المصدر الرسمي **لا يؤكد** {claim}. ما يذكره هو:",
        "Resmî kaynak {claim} bilgisini **doğrulamıyor**. Kaynakta yazan:",
    ),
    "premise_ok": (
        "Yes, the official source says the same:",
        "نعم، المصدر الرسمي يذكر ذلك:",
        "Evet, resmî kaynak da aynısını söylüyor:",
    ),
    "level_only": (
        "**{name}** is listed for {levels} study only, not {asked} {cite}.",
        "**{name}** مخصصة لمرحلة {levels} فقط، وليس {asked} {cite}.",
        "**{name}** yalnızca {levels} düzeyi için listeleniyor, {asked} için değil {cite}.",
    ),
    "two_passports": (
        "With two citizenships, either one may exclude you. Please read the nationality rule closely:",
        "عند وجود جنسيتين قد تمنعك إحداهما من التقديم. يُرجى قراءة شرط الجنسية بعناية:",
        "İki vatandaşlığınız varsa biri başvurunuza engel olabilir. Lütfen uyruk şartını dikkatle okuyun:",
    ),
    "year_unknown": (
        "**{name}** {year} has not been published yet in the official sources I have. The newest call I know is {cycle}:",
        "لم يُنشر شيء عن **{name}** لعام {year} في المصادر المتاحة لدي. أحدث دورة أعرفها هي {cycle}:",
        "**{name}** {year} için elimdeki kaynaklarda yayımlanmış bilgi yok. Bildiğim en yeni çağrı {cycle}:",
    ),
    "thanks": (
        "You're welcome. Ask me anything else about a scholarship.",
        "على الرحب والسعة. اسألني عن أي منحة أخرى.",
        "Rica ederim. Başka bir burs hakkında da sorabilirsiniz.",
    ),
    "topic_not_stated": (
        "The official page I have for **{name}** does not state {topics} {cite}. Please check it on the official page.",
        "الصفحة الرسمية المتاحة لدي عن **{name}** لا تذكر {topics} {cite}. يُرجى التأكد من الصفحة الرسمية.",
        "**{name}** için elimdeki resmî sayfa {topics} belirtmiyor {cite}. Lütfen resmî sayfadan kontrol edin.",
    ),
    "country_listed": (
        "Yes, the call of **{name}** names **{country}** in its country lists {cite}.",
        "نعم، يذكر إعلان **{name}** **{country}** في قوائم الدول {cite}.",
        "Evet, **{name}** çağrısının ülke listelerinde **{country}** yer alıyor {cite}.",
    ),
    "country_quota": (
        "Quotas and tracks can differ by country, so check your country's line in the call.",
        "قد تختلف الحصص ومسارات التقديم من دولة لأخرى، فراجع سطر دولتك في الإعلان.",
        "Kontenjan ve başvuru yolu ülkeye göre değişebilir; çağrıda ülkenizin satırına bakın.",
    ),
    "country_not_listed": (
        "I could not confirm from the text I have whether **{country}** is on the country list of **{name}**. Please check the official page.",
        "لا يمكنني التأكد من النص المتاح لدي إن كانت **{country}** ضمن قائمة الدول في **{name}**. يُرجى مراجعة الصفحة الرسمية.",
        "**{country}** ülkesinin **{name}** ülke listesinde olup olmadığını elimdeki metinden doğrulayamıyorum. Lütfen resmî sayfadan kontrol edin.",
    ),
    "country_rule_met": (
        "Citizens of **{country}** meet the published nationality rule of **{name}** {cite}. The other rules still apply:",
        "مواطنو **{country}** يستوفون شرط الجنسية المنشور في **{name}** {cite}. وتبقى الشروط الأخرى سارية:",
        "**{country}** vatandaşları **{name}** için yayımlanan uyruk şartını karşılıyor {cite}. Diğer şartlar da geçerli:",
    ),
    "country_rule_not": (
        "Citizens of **{country}** do **not meet** the published nationality rule of **{name}** {cite}:",
        "مواطنو **{country}** **لا يستوفون** شرط الجنسية المنشور في **{name}** {cite}:",
        "**{country}** vatandaşları **{name}** için yayımlanan uyruk şartını **karşılamıyor** {cite}:",
    ),
    "about_levels": (
        "**{name}** is listed for: **{value}** {cite}.",
        "**{name}** متاحة لمرحلة: **{value}** {cite}.",
        "**{name}** şu düzeyler için listeleniyor: **{value}** {cite}.",
    ),
    "about_provider": (
        "**{name}** is offered by **{value}** {cite}.",
        "الجهة المانحة لـ **{name}**: **{value}** {cite}.",
        "**{name}** bursunu veren kurum: **{value}** {cite}.",
    ),
    "about_country": (
        "**{name}** is for study in **{value}** {cite}.",
        "**{name}** للدراسة في **{value}** {cite}.",
        "**{name}** şu ülkede öğrenim içindir: **{value}** {cite}.",
    ),
    "is_programme": (
        "This is an Erasmus Mundus study programme, not a separate scholarship. Scholarships are awarded through the programme itself.",
        "هذا برنامج دراسي ضمن إيراسموس موندوس وليس منحة مستقلة. تُقدَّم المنح من خلال البرنامج نفسه.",
        "Bu bir Erasmus Mundus programıdır, ayrı bir burs değildir. Burslar programın kendisi üzerinden verilir.",
    ),
    "duration": (
        "- Duration: **{months} months**{years} {cite}",
        "- المدة: **{months} شهرًا**{years} {cite}",
        "- Süre: **{months} ay**{years} {cite}",
    ),
    # currency
    "converted": (
        "- {amount} ≈ **{result}** {cite}",
        "- {amount} ≈ **{result}** {cite}",
        "- {amount} ≈ **{result}** {cite}",
    ),
    "rate_note": (
        "Converted with the European Central Bank reference rate of {date}. Banks use slightly different rates.",
        "التحويل بسعر البنك المركزي الأوروبي المرجعي ليوم {date}. تختلف أسعار البنوك قليلًا.",
        "Avrupa Merkez Bankası'nın {date} tarihli referans kuruyla hesaplandı. Bankaların kurları biraz farklıdır.",
    ),
    "rate_missing": (
        "The exchange rate is not available right now, so I cannot convert this. Please try again later.",
        "سعر الصرف غير متاح الآن، لذلك لا أستطيع التحويل. حاول مرة أخرى لاحقًا.",
        "Döviz kuru şu anda alınamıyor, bu yüzden dönüştüremiyorum. Lütfen daha sonra deneyin.",
    ),
    "rate_unsupported": (
        "The European Central Bank publishes no reference rate for {code}, so I do not convert into it. I can convert into EUR, USD, GBP or TRY.",
        "لا ينشر البنك المركزي الأوروبي سعرًا مرجعيًا لعملة {code}، لذلك لا أحوّل إليها. أستطيع التحويل إلى EUR أو USD أو GBP أو TRY.",
        "Avrupa Merkez Bankası {code} için referans kur yayımlamıyor, bu yüzden dönüştürmüyorum. EUR, USD, GBP veya TRY'ye çevirebilirim.",
    ),
    # comparisons
    "compare_first": (
        "**{name}** closes first, on **{date}**.",
        "**{name}** تُغلق أولًا، في **{date}**.",
        "Önce **{name}** kapanıyor: **{date}**.",
    ),
    "compare_same": (
        "Both close on **{date}**.",
        "كلتاهما تُغلق في **{date}**.",
        "İkisi de **{date}** tarihinde kapanıyor.",
    ),
    "compare_more": (
        "**{name}** pays more in this comparison.",
        "**{name}** تدفع مبلغًا أكبر في هذه المقارنة.",
        "Bu karşılaştırmada **{name}** daha fazla ödüyor.",
    ),
    "compare_more_too": (
        "It also pays more in this comparison.",
        "وهي أيضًا تدفع مبلغًا أكبر في هذه المقارنة.",
        "Bu karşılaştırmada daha fazla ödeyen de o.",
    ),
    "compare_units": (
        "The amounts use different currencies or periods, so I do not rank them.",
        "المبالغ بعملات أو فترات مختلفة، لذلك لا أرتّبها.",
        "Tutarlar farklı para birimi veya dönemlerde olduğu için sıralamıyorum.",
    ),
    # deadlines
    "deadline_open": (
        "**{name}** ({cycle}) is open until **{date}** {cite}.",
        "التقديم على **{name}** ({cycle}) مفتوح حتى **{date}** {cite}.",
        "**{name}** ({cycle}) başvuruları **{date}** tarihine kadar açık {cite}.",
    ),
    "opening_unknown": (
        "The source does not say when applications open.",
        "المصدر لا يذكر موعد فتح التقديم.",
        "Kaynak, başvuruların ne zaman açılacağını belirtmiyor.",
    ),
    "deadline_date": (
        "The deadline for **{name}** ({cycle}) is **{date}** {cite}.",
        "الموعد النهائي للتقديم على **{name}** ({cycle}) هو **{date}** {cite}.",
        "**{name}** ({cycle}) için son başvuru tarihi **{date}** {cite}.",
    ),
    "deadline_window": (
        "**{name}** ({cycle}) opens on **{opens}** and closes on **{date}** {cite}.",
        "يفتح التقديم على **{name}** ({cycle}) في **{opens}** ويغلق في **{date}** {cite}.",
        "**{name}** ({cycle}) başvuruları **{opens}** tarihinde açılıyor, **{date}** tarihinde kapanıyor {cite}.",
    ),
    "opens_only": (
        "**{name}** ({cycle}) opens on **{opens}** {cite}. The deadline is not published yet.",
        "يفتح التقديم على **{name}** ({cycle}) في **{opens}** {cite}. الموعد النهائي لم يُعلن بعد.",
        "**{name}** ({cycle}) başvuruları **{opens}** tarihinde açılıyor {cite}. Son tarih henüz açıklanmadı.",
    ),
    "deadline_past": (
        "**{name}** ({cycle}) is closed. The deadline was **{date}** {cite}.",
        "التقديم على **{name}** ({cycle}) مغلق. كان الموعد النهائي **{date}** {cite}.",
        "**{name}** ({cycle}) başvuruları kapandı. Son tarih **{date}** idi {cite}.",
    ),
    "closed": (
        "**{name}** ({cycle}) is closed for this cycle {cite}. No exact closing date is recorded.",
        "التقديم على **{name}** ({cycle}) مغلق لهذه الدورة {cite}. لا يوجد تاريخ إغلاق دقيق مسجل.",
        "**{name}** ({cycle}) bu dönem için kapalı {cite}. Kesin kapanış tarihi kayıtlı değil.",
    ),
    "open_no_date": (
        "**{name}** ({cycle}) is open {cite}. The deadline is on the official page.",
        "التقديم على **{name}** ({cycle}) مفتوح {cite}. الموعد النهائي موجود في الصفحة الرسمية.",
        "**{name}** ({cycle}) başvuruları açık {cite}. Son tarih resmî sayfada.",
    ),
    "deadline_unknown": (
        "No confirmed dates for **{name}** yet. The official source does not state them {cite}.",
        "لا توجد مواعيد مؤكدة لـ **{name}** حتى الآن، فالمصدر الرسمي لا يذكرها {cite}.",
        "**{name}** için henüz doğrulanmış tarih yok; resmî kaynak belirtmiyor {cite}.",
    ),
    "previous_deadline": (
        "The last call ({cycle}) closed on {date} {cite}.",
        "أُغلقت الدورة السابقة ({cycle}) في {date} {cite}.",
        "Önceki çağrı ({cycle}) {date} tarihinde kapandı {cite}.",
    ),
    # facts
    "facts_intro": (
        "**{name}**, {cycle} call:",
        "**{name}**، دورة {cycle}:",
        "**{name}**, {cycle} çağrısı:",
    ),
    "facts_intro_level": (
        "**{name}**, {level}, {cycle} call:",
        "**{name}**، {level}، دورة {cycle}:",
        "**{name}**, {level}, {cycle} çağrısı:",
    ),
    "old_cycle": (
        "These details come from the {cycle} call, which is closed. They may change in the next call.",
        "هذه التفاصيل من دورة {cycle} المغلقة، وقد تتغير في الدورة القادمة.",
        "Bu bilgiler kapanmış olan {cycle} çağrısına ait; bir sonraki çağrıda değişebilir.",
    ),
    "up_to": ("up to {amount}", "حتى {amount}", "en fazla {amount}"),
    "covered": ("covered", "مغطاة", "karşılanıyor"),
    "not_covered": ("not included", "غير مشمول", "dahil değil"),
    "funding_line": (
        "**{name}** is {funding} {cite}.",
        "**{name}**: {funding} {cite}.",
        "**{name}** {funding} {cite}.",
    ),
    "funding_short": (
        "- Funding: **{funding}** {cite}",
        "- التمويل: **{funding}** {cite}",
        "- Destek: **{funding}** {cite}",
    ),
    "list_closed": (
        "Closed for this cycle: {names}.",
        "مغلقة لهذه الدورة: {names}.",
        "Bu dönem için kapalı: {names}.",
    ),
    "official_words": (
        "The official page of **{name}** says:",
        "نص الصفحة الرسمية لـ **{name}**:",
        "**{name}** resmî sayfasında şöyle yazıyor:",
    ),
    "not_stated": (
        "I could not find this for **{name}** in the official sources I have. Please check the official page.",
        "لم أجد هذه المعلومة عن **{name}** في المصادر الرسمية المتاحة لدي. يُرجى مراجعة الصفحة الرسمية.",
        "**{name}** için bu bilgiyi elimdeki resmî kaynaklarda bulamadım. Lütfen resmî sayfaya bakın.",
    ),
    "level_not_covered": (
        "I have no verified record of **{name}** for {level} study. Please check the official page.",
        "لا يوجد لدي سجل موثق عن **{name}** لمرحلة {level}. يُرجى مراجعة الصفحة الرسمية.",
        "**{name}** için {level} düzeyinde doğrulanmış bir kaydım yok. Lütfen resmî sayfaya bakın.",
    ),
    "apply": (
        "Apply through the official page: {link} {cite}",
        "التقديم من خلال الصفحة الرسمية: {link} {cite}",
        "Başvuru resmî sayfadan yapılır: {link} {cite}",
    ),
    "grades": (
        "Minimum GPA on your scale: {scales}",
        "الحد الأدنى للمعدل حسب مقياسك: {scales}",
        "Kendi ölçeğinize göre en düşük not ortalaması: {scales}",
    ),
    "documents_partial": (
        "This is not the full document list. Check the official call for the rest.",
        "هذه ليست القائمة الكاملة للمستندات. راجع الإعلان الرسمي لبقيتها.",
        "Bu, belge listesinin tamamı değildir. Kalanı için resmî çağrıya bakın.",
    ),
    "greeting": (
        "Hello. Ask me about a scholarship: its deadline, funding, requirements or how to apply.",
        "أهلًا بك. اسألني عن أي منحة: موعدها النهائي أو تمويلها أو شروطها أو طريقة التقديم.",
        "Merhaba. Bir bursun son tarihini, desteğini, şartlarını veya başvuru yolunu sorabilirsiniz.",
    ),
    "passages": (
        "Closest official text for **{name}**:",
        "أقرب نص رسمي عن **{name}**:",
        "**{name}** için en yakın resmî metin:",
    ),
    # eligibility against the profile
    "verdict_not": (
        "Based on your profile, **at least one rule is not met** for {name} ({cycle}).",
        "بناءً على ملفك، هناك **شرط واحد على الأقل غير مستوفى** في {name} ({cycle}).",
        "Profilinize göre {name} ({cycle}) için **en az bir şart karşılanmıyor**.",
    ),
    "verdict_dates": (
        "The {cycle} call for {name} is closed, and **your graduation date is after its cut-off**. The next call will set a new date, so this does not rule you out.",
        "دورة {cycle} من {name} مغلقة، و**تاريخ تخرجك بعد الموعد الذي حددته**. ستحدد الدورة القادمة تاريخًا جديدًا، لذلك هذا لا يستبعدك.",
        "{name} için {cycle} çağrısı kapandı ve **mezuniyet tarihiniz o çağrının sınırından sonra**. Yeni çağrı yeni bir tarih belirleyecek; bu sizi elemez.",
    ),
    "verdict_open": (
        "No rule rules you out for {name} ({cycle}), but **some information is still missing or must be checked by you**.",
        "لا يوجد شرط يستبعدك من {name} ({cycle})، لكن **ما زالت هناك معلومات ناقصة أو تحتاج إلى مراجعتك**.",
        "{name} ({cycle}) için sizi eleyen bir şart yok; ancak **bazı bilgiler eksik veya sizin kontrolünüz gerekiyor**.",
    ),
    "verdict_met": (
        "Your profile meets every rule I could check for {name} ({cycle}).",
        "ملفك يستوفي كل الشروط التي أمكن فحصها في {name} ({cycle}).",
        "Profiliniz {name} ({cycle}) için kontrol edebildiğim tüm şartları karşılıyor.",
    ),
    "add_to_profile": (
        "Add to your profile: {items}.",
        "أضف إلى ملفك: {items}.",
        "Profilinize ekleyin: {items}.",
    ),
    "nothing_missing": (
        "Your profile has every detail the automatic check needs.",
        "ملفك يحتوي على كل المعلومات التي يحتاجها الفحص الآلي.",
        "Profilinizde otomatik kontrolün ihtiyaç duyduğu tüm bilgiler var.",
    ),
    "check_yourself": (
        "Check yourself: {items}.",
        "راجع بنفسك: {items}.",
        "Kendiniz kontrol edin: {items}.",
    ),
    "not_a_promise": (
        "Meeting the rules does not guarantee selection.",
        "استيفاء الشروط لا يضمن القبول.",
        "Şartları karşılamak kabul garantisi vermez.",
    ),
    "no_automatic_check": (
        "ScholarAI cannot check {name} against your profile automatically. Compare these conditions with your own details.",
        "لا يستطيع ScholarAI مقارنة شروط {name} ببياناتك تلقائيًا. راجع هذه الشروط بنفسك.",
        "ScholarAI, {name} şartlarını profilinizle otomatik olarak karşılaştıramıyor. Bu şartları kendi bilgilerinizle karşılaştırın.",
    ),
    "ask_profile": (
        "Turn on “Use my profile and CV” to check these rules against your own details.",
        "فعّل «استخدام ملفي» لمقارنة هذه الشروط ببياناتك.",
        "Bu şartları kendi bilgilerinizle karşılaştırmak için “Profilimi kullan” seçeneğini açın.",
    ),
    # other behaviour
    "chances": (
        "Nobody can promise or predict selection, and I will not estimate a chance. I can check which published rules you meet and what is missing from your application.",
        "لا يمكن لأحد أن يعد بالقبول أو يتوقعه، ولن أقدّر لك احتمالًا. أستطيع أن أفحص الشروط المنشورة التي تستوفيها وما ينقص طلبك.",
        "Kabulü kimse garanti edemez veya öngöremez; bir olasılık da vermem. Hangi yayımlanmış şartları karşıladığınızı ve başvurunuzda neyin eksik olduğunu kontrol edebilirim.",
    ),
    "clarify": (
        "Which scholarship do you mean? You can type its name or choose one.",
        "أي منحة تقصد؟ اكتب اسمها أو اختر واحدة.",
        "Hangi bursu kastediyorsunuz? Adını yazabilir veya birini seçebilirsiniz.",
    ),
    "abstain": (
        "I can only answer questions about scholarships and your applications. Try asking about a deadline, a requirement or funding.",
        "أستطيع الإجابة فقط عن المنح الدراسية وطلباتك. جرّب السؤال عن موعد نهائي أو شرط أو تمويل.",
        "Yalnızca burslar ve başvurularınızla ilgili soruları yanıtlayabilirim. Son tarih, şart veya burs desteği hakkında sorabilirsiniz.",
    ),
    "unknown_name": (
        "I have no verified record of “{name}”, so I cannot answer about it. If you have its official page, import it and I will read its requirements.",
        "لا يوجد لدي سجل موثق باسم «{name}»، لذلك لا أستطيع الإجابة عنها. إذا كانت لديك صفحتها الرسمية فأضفها وسأقرأ شروطها.",
        "“{name}” için doğrulanmış bir kaydım yok, bu yüzden yanıt veremem. Resmî sayfası varsa içe aktarın, şartlarını okuyayım.",
    ),
    "nothing_found": (
        "I could not find an answer to this in the official sources I have. Try naming the scholarship, or ask about its deadline, funding or requirements.",
        "لم أجد إجابة لهذا السؤال في المصادر الرسمية المتاحة لدي. جرّب ذكر اسم المنحة أو السؤال عن موعدها أو تمويلها أو شروطها.",
        "Bu sorunun yanıtını elimdeki resmî kaynaklarda bulamadım. Bursun adını yazmayı ya da son tarih, destek veya şartlarını sormayı deneyin.",
    ),
    "list_intro": (
        "{count} matching {what}. Nearest deadlines first:",
        "عدد النتائج المطابقة: {count} ({what}). الأقرب موعدًا أولًا:",
        "{count} sonuç bulundu ({what}). En yakın son tarih önce:",
    ),
    "list_intro_programmes": (
        "No separate scholarship matches, but {count} degree programmes that offer their own scholarships do ({what}):",
        "لا توجد منحة مستقلة مطابقة، لكن هناك {count} من البرامج الدراسية التي تقدم منحًا خاصة بها ({what}):",
        "Eşleşen ayrı bir burs yok, ancak kendi bursunu sunan {count} program var ({what}):",
    ),
    "list_programmes": (
        "Another {count} degree programmes that match also offer their own scholarships.",
        "وهناك أيضًا {count} من البرامج الدراسية المطابقة التي تقدم منحًا خاصة بها.",
        "Ayrıca eşleşen {count} program da kendi bursunu sunuyor.",
    ),
    "erasmus": (
        "Erasmus Mundus is a group of joint master's degrees taught by several universities together. I have {count} of these programmes on record. Name one, or open the list.",
        "إيراسموس موندوس مجموعة من برامج الماجستير المشتركة تقدمها عدة جامعات معًا. لدي {count} من هذه البرامج. اذكر اسم أحدها أو افتح القائمة.",
        "Erasmus Mundus, birkaç üniversitenin birlikte yürüttüğü ortak yüksek lisans programlarıdır. Kayıtlarımda {count} program var. Birinin adını yazın veya listeyi açın.",
    ),
    "list_unchecked": (
        "This list does not check grade or nationality rules. Open a scholarship to check your eligibility.",
        "هذه القائمة لا تفحص شروط المعدل أو الجنسية. افتح أي منحة لفحص أهليتك.",
        "Bu liste not ortalaması ve uyruk şartlarını kontrol etmez. Uygunluğunuzu görmek için bir bursu açın.",
    ),
    "list_row": (
        "**{name}**, {place}: {funding}, {when} {cite}",
        "**{name}**، {place}: {funding}، {when} {cite}",
        "**{name}**, {place}: {funding}, {when} {cite}",
    ),
    "list_none": (
        "No verified scholarship matches all of that right now. Try fewer conditions, or browse Discover.",
        "لا توجد حاليًا منحة موثقة تطابق كل هذه الشروط. جرّب شروطًا أقل أو تصفّح صفحة الاستكشاف.",
        "Şu anda bu koşulların tümüne uyan doğrulanmış bir burs yok. Daha az koşul deneyin veya Keşfet sayfasına bakın.",
    ),
    "until": ("deadline {date}", "الموعد النهائي {date}", "son tarih {date}"),
    "opens_on": ("opens {date}", "يفتح في {date}", "{date} tarihinde açılıyor"),
    "open_check": (
        "open, deadline on the official page",
        "مفتوحة، والموعد في الصفحة الرسمية",
        "açık, son tarih resmî sayfada",
    ),
    "date_unknown": ("dates not confirmed", "المواعيد غير مؤكدة", "tarihler doğrulanmadı"),
    "what_open": ("open scholarships", "منح مفتوحة", "açık burs"),
    "what_all": ("scholarships", "منح", "burs"),
    "what_full_open": (
        "open, fully funded scholarships",
        "منح مفتوحة ممولة بالكامل",
        "açık ve tam burslu program",
    ),
    "what_full": ("fully funded scholarships", "منح ممولة بالكامل", "tam burslu program"),
    "all_countries": ("several countries", "عدة دول", "birden çok ülke"),
    # suggested next questions
    "next_deadline": (
        "When is the deadline?",
        "متى آخر موعد للتقديم؟",
        "Son başvuru tarihi ne zaman?",
    ),
    "next_funding": ("What does it cover?", "ماذا تغطي؟", "Neleri kapsıyor?"),
    "next_eligibility": ("What are the requirements?", "ما هي الشروط؟", "Şartları neler?"),
    "next_documents": (
        "Which documents do I need?",
        "ما هي المستندات المطلوبة؟",
        "Hangi belgeler gerekiyor?",
    ),
    "next_nationality": (
        "Which nationalities can apply?",
        "ما هي الجنسيات المؤهلة؟",
        "Hangi ülke vatandaşları başvurabilir?",
    ),
    # buttons
    "link_official": ("Official page", "الصفحة الرسمية", "Resmî sayfa"),
    "link_details": ("See details", "عرض التفاصيل", "Ayrıntılar"),
    "link_discover": ("See all results", "عرض كل النتائج", "Tüm sonuçları gör"),
    "link_import": ("Import a scholarship", "إضافة منحة", "Burs içe aktar"),
    "link_analyses": (
        "Check my eligibility",
        "فحص أهليتي",
        "Uygunluğumu kontrol et",
    ),
    "link_profile": ("Update my profile", "تحديث ملفي", "Profilimi güncelle"),
}


def t(key: str, lang: str, **values) -> str:
    text = T[key][("en", "ar", "tr").index(lang)]
    return text.format(**values) if values else text


def pick(table: dict, key: str, lang: str) -> str:
    row = table.get(key)
    return row[("en", "ar", "tr").index(lang)] if row else key


def catalog_label(label: str, lang: str) -> str:
    if lang == "en":
        return LABELS_EN.get(label, label)
    row = LABELS.get(label)
    return row[0 if lang == "ar" else 1] if row else label
