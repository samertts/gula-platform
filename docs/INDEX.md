# دليل وثائق GULA Platform

هذا الفهرس هو **نقطة الدخول إلى وثائق المشروع**. ابدأ بالمسار الأقصر المناسب لدورك، ثم انتقل إلى المراجع التفصيلية عند الحاجة. تبقى الوثائق والتقارير التاريخية في مواضعها الحالية للحفاظ على قابلية التتبع والروابط القديمة.

| إن كنت تريد… | ابدأ هنا | ثم انتقل إلى |
|---|---|---|
| تشغيل المشروع أو المساهمة فيه | [Start Here](START_HERE.md) | [دليل المساهمة](../CONTRIBUTING.md) و[دليل الاختبارات](testing/) |
| إصدار تغيير بأمان | [دليل Staging](STAGING_RUNBOOK.md) | [سجل بوابة إصدار السلامة وUAT](RELEASE_CLINICAL_SAFETY_UAT_GATE_STATUS_AR.md)، [حالات حافة UAT للدفعة الأولى](UAT_BATCH1_LIMS_EDGE_CASES_AR.md)، [سياسة الفروع والدمج](BRANCHING_AND_MERGE_POLICY_AR.md)، [دليل المراقبة وUAT السريري](CLINICAL_SAFETY_OBSERVABILITY_UAT_RUNBOOK_AR.md)، [إرشادات النشر](deployment/) و[دليل الإنتاج](production/) |
| تشغيل تجربة LIS والتشغيل البيني | [دليل تجربة LIS](LIMS_PILOT_RUNBOOK_AR.md) | [دليل MHD/PIXm](MHD_PIXM_PRACTICAL_IMPLEMENTATION_AR.md)، [استراتيجية FHIR](FHIR_R4_NATIONAL_EXPANSION_AR.md)، و[ADR-011](architecture/ADR-011-fhir-strategy.md) |
| فهم البنية التقنية | [العمارة](architecture/) | [قرارات البنية](adr/) و[واجهات API](api/) |
| مراجعة الضوابط الأمنية والقانونية | [الأمن](security/) | [السجل القانوني العراقي](legal/IRAQ_HEALTH_PLATFORM_LEGAL_REGISTER_AR.md)، [حساب المواطن والوردية والتفويض السريري](architecture/CITIZEN_ACCOUNT_AND_DUTY_AUTHORIZATION_AR.md)، [مصفوفة إعادة الاستخدام والتراخيص](portfolio/REUSE_AND_LICENSE_MATRIX_AR.md)، [تقرير تعزيز أمان المنصة](SECURITY_HARDENING_20260815_AR.md) و[سياسة الإبلاغ](../SECURITY.md) |
| العمل على نطاق صحي أو تشغيلي | [النطاقات](domain/) | [كتالوج نطاق المنصة الصحية الوطنية](NATIONAL_HEALTH_PLATFORM_PRODUCT_SCOPE_AR.md)، [الرعاية الصحية](healthcare/) و[NIAM](niam/) |
| تشغيل الصيدلية والبيع والصرف | [تقرير POS وسجل العلاج](PHARMACY_POS_20260815_AR.md) | [pharmacy-platform](pharmacy-platform/) و[وثائق الفوترة](billing/) |
| فهم قرارات الإصدار والجودة | [الإصدارات](release/) | [الجودة](quality/) و[الأداء](performance/) |

## خريطة الوثائق

| المجال | المحتوى |
|---|---|
| **البدء والهندسة** | [Start Here](START_HERE.md)، [architecture](architecture/)، [engineering](engineering/)، [api](api/) |
| **التشغيل والإطلاق** | [deployment](deployment/)، [operations](operations/)، [runbooks](runbooks/)، [production](production/)، [testing](testing/)، [سجل بوابة إصدار السلامة وUAT](RELEASE_CLINICAL_SAFETY_UAT_GATE_STATUS_AR.md)، [حالات حافة UAT للدفعة الأولى](UAT_BATCH1_LIMS_EDGE_CASES_AR.md)، [سياسة الفروع والدمج](BRANCHING_AND_MERGE_POLICY_AR.md)، [المراقبة وUAT السريري](CLINICAL_SAFETY_OBSERVABILITY_UAT_RUNBOOK_AR.md)، [دليل الدمج التلقائي](operations/PR_AUTO_MERGE_RUNBOOK.md) |
| **الأمن والامتثال** | [security](security/)، [governance](governance/)، [standards](standards/)، [trust](trust/)، [السجل القانوني العراقي](legal/IRAQ_HEALTH_PLATFORM_LEGAL_REGISTER_AR.md) |
| **المنتج والمنصات** | [platform](platform/)، [frontend](frontend/)، [pharmacy-platform](pharmacy-platform/)، [radiology-platform](radiology-platform/)، [nursing-platform](nursing-platform/) |
| **البيانات والتكامل** | [database](database/)، [events](events/)، [api](api/)، [niam](niam/)، [حساب المواطن والتفويض السريري](architecture/CITIZEN_ACCOUNT_AND_DUTY_AUTHORIZATION_AR.md)، [دليل تجربة LIS](LIMS_PILOT_RUNBOOK_AR.md)، [MHD/PIXm](MHD_PIXM_PRACTICAL_IMPLEMENTATION_AR.md) |
| **القياس والجودة** | [performance](performance/)، [metrics](metrics/)، [quality](quality/)، [technical-debt](technical-debt/) |
| **السجل والقرارات** | [adr](adr/)، [decisions](decisions/)، [release](release/)، [reports](reports/)، [مصفوفة إعادة استخدام المستودعات والتراخيص](portfolio/REUSE_AND_LICENSE_MATRIX_AR.md) |
| **البحث والخطط** | [research](research/)، [دراسة النظام الصحي العراقي](IRAQ_HEALTH_SYSTEM_DIGITAL_TRANSFORMATION_STUDY_AR.md)، [كتالوج نطاق المنصة الصحية الوطنية](NATIONAL_HEALTH_PLATFORM_PRODUCT_SCOPE_AR.md)، [خارطة FHIR الوطنية](FHIR_R4_NATIONAL_EXPANSION_AR.md)، [roadmap](../ROADMAP.md)، [programs](programs/) |

## وثائق الجذر التاريخية

توجد في جذر المستودع تقارير وشهادات ومراجع صادرة ضمن مراحل سابقة. لا تُعد هذه الصفحات بديلاً عن الأدلة التشغيلية أعلاه. عند الحاجة إلى تقرير محدد، استخدم [سجل التغييرات](../CHANGELOG.md)، أو راجع مجلد [التقارير](reports/) أولاً، ثم انتقل إلى الملف التاريخي المرتبط.

## مبادئ التنظيم

> استخدم `docs/` للوثائق الجديدة الدائمة، وضع دليل التشغيل في `docs/runbooks/` أو أضف رابطاً إليه من هذا الفهرس، واحتفظ بتقارير التنفيذ المؤرخة في `docs/reports/`. لا تنقل وثيقة جذرية أو تاريخية إلا مع تحديث جميع روابطها واختبارها.

للملاحظات المتعلقة بالوثائق، افتح طلباً من قالب [توثيق](../.github/ISSUE_TEMPLATE/documentation.md) أو قدّم تحسيناً عبر [دليل المساهمة](../CONTRIBUTING.md).
