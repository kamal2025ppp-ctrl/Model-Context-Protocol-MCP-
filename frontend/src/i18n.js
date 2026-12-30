import { ref, watchEffect } from 'vue'
export const lang = ref(localStorage.getItem('sentinel-language') === 'en' ? 'en' : 'ar')
export const theme = ref(localStorage.getItem('sentinel-theme') === 'light' ? 'light' : 'dark')
export const tr = (ar, en) => lang.value === 'ar' ? ar : en
watchEffect(() => {
  document.documentElement.lang = lang.value
  document.documentElement.dir = lang.value === 'ar' ? 'rtl' : 'ltr'
  document.documentElement.dataset.theme = theme.value
  localStorage.setItem('sentinel-language', lang.value)
  localStorage.setItem('sentinel-theme', theme.value)
})
const labels = {
  id:['المعرف','ID'], name:['الاسم','Name'], username:['اسم المستخدم','Username'], display_name:['الاسم المعروض','Display name'],
  role:['الدور','Role'], is_active:['نشط','Active'], owner_id:['المالك','Owner ID'], owner_active:['المالك نشط','Owner active'],
  credential_valid:['اعتماد صالح','Valid credential'], expires_at:['الانتهاء','Expires at'], created_at:['تاريخ الإنشاء','Created at'],
  server_id:['الخادم','Server ID'], profile_key:['ملف التشغيل','Profile key'], protocol_version:['البروتوكول','Protocol'],
  profile_available:['الملف متاح','Profile available'], connection_state:['الاتصال','Connection'], is_enabled:['مفعّل','Enabled'], last_seen_at:['آخر ظهور','Last seen'],
  public_name:['الاسم العام','Public name'], status:['الحالة','Status'], version_no:['الإصدار','Version'], definition_hash:['بصمة التعريف','Definition hash'],
  policy_hash:['بصمة السياسة','Policy hash'], review_status:['المراجعة','Review status'], integrity_valid:['السلامة','Integrity'],
  discovered_at:['الاكتشاف','Discovered at'], reviewed_at:['وقت المراجعة','Reviewed at'], reviewer_id:['المراجع','Reviewer ID'],
  tool_name:['الأداة','Tool'], agent_id:['العميل','Agent ID'], agent_name:['اسم العميل','Agent name'], action:['العملية','Action'],
  decision:['القرار','Decision'], execution_status:['التنفيذ','Execution'], response_status:['النتيجة','Response'], reason_code:['السبب','Reason'],
  processing_ms:['المدة ms','Processing ms'], event_type:['نوع الحدث','Event type'], severity:['الخطورة','Severity'],
  call_id:['الاستدعاء','Call ID'], definition_id:['التعريف','Definition ID'], policy_id:['السياسة','Policy ID'],
  author_id:['المنشئ','Author'], activated_at:['التفعيل','Activated at'], user_id:['المستخدم','User ID'], event_code:['العملية','Event code'],
  object_ref:['المرجع','Object reference'], outcome:['النتيجة','Outcome'], code:['الرمز','Code'], description:['الوصف','Description'],
  active:['نشط','Active'], revoked_at:['الإلغاء','Revoked at'], size_bytes:['الحجم بالبايت','Size (bytes)'],
  calls:['الاستدعاءات','Calls'], allowed:['المسموحة','Allowed'], denied:['المرفوضة','Denied'], requires_approval:['تتطلب موافقة','Require approval'],
  succeeded:['نجحت','Succeeded'], blocked:['محجوبة','Blocked'], resource:['المورد','Resource'], effect:['التأثير','Effect'],
  note:['الملاحظة','Review note'], password:['كلمة المرور','Password'], expected:['القرار المتوقع','Expected decision'],
  current_password:['كلمة المرور الحالية','Current password'], new_password:['كلمة المرور الجديدة','New password'],
  resource_argument:['حقل المورد','Resource argument'], acknowledge_indicators:['اطلعت على مؤشرات الاشتباه','Acknowledge indicators'],
  reason:['السبب','Reason'], other_id:['الإصدار الآخر','Other definition ID'], search:['بحث','Search'], start:['بداية الفترة','From'], end:['نهاية الفترة','To'],
  active_tools:['الأدوات النشطة','Active tools'], pending_approvals:['الموافقات المعلقة','Pending approvals'], open_events:['التنبيهات المفتوحة','Open events'],
  valid_agent_credentials:['الاعتمادات الصالحة','Valid credentials'], users:['المستخدمون','Users'], agents:['العملاء','Agents'], servers:['الخوادم','Servers'], tools:['الأدوات','Tools']
}
Object.assign(labels,{
 password_confirm:['تأكيد كلمة المرور','Confirm password'],new_password_confirm:['تأكيد كلمة المرور الجديدة','Confirm new password'],
 sort:['الترتيب','Sort order'],current:['الجلسة الحالية','Current session'],role_id:['معرّف الدور','Role ID'],permissions:['الصلاحيات','Permissions'],
 tool_id:['معرّف الأداة','Tool ID'],approval_id:['معرّف الموافقة','Approval ID'],arguments_hash:['بصمة المدخلات','Arguments fingerprint'],
 arguments_safe:['ملخص المدخلات الآمن','Safe argument summary'],argument_count:['عدد المدخلات','Argument count'],redacted:['منقّح','Redacted'],
 resource_key:['بصمة المورد','Resource fingerprint'],review_note:['ملاحظة المراجعة','Review note'],consumed_at:['وقت الاستخدام','Consumed at'],
 dispatched_at:['وقت الإرسال','Dispatched at'],finished_at:['وقت الانتهاء','Finished at'],database:['قاعدة البيانات','Database'],
 gateway:['البوابة الأمنية','Gateway'],policy:['السياسة النشطة','Active policy'],opa:['محرك السياسات OPA','OPA policy engine'],
 opa_live_probe:['فحص OPA المباشر','Live OPA probe'],as_of:['وقت الرصد','Observed at'],version:['الإصدار','Version'],
 definition:['تعريف الأداة','Tool definition'],inputSchema:['مخطط المدخلات','Input schema'],outputSchema:['مخطط المخرجات','Output schema'],
 annotations:['البيانات الوصفية','Annotations'],resource_binding:['ربط المورد','Resource binding'],rego_source:['شيفرة سياسة Rego','Rego policy source'],
 indicators:['مؤشرات الاشتباه','Indicators'],details:['التفاصيل','Details'],reason_code:['سبب القرار','Decision reason'],
 old_role:['الدور السابق','Previous role'],new_role:['الدور الجديد','New role'],fields:['الحقول','Fields'],changed_fields:['الحقول المتغيرة','Changed fields'],
 credential:['اعتماد الوصول','Access credential'],backup_id:['معرّف النسخة الاحتياطية','Backup ID'],settings:['الإعدادات','Settings'],
 new:['جديدة','New'],changed:['متغيرة','Changed'],unchanged:['دون تغيير','Unchanged'],missing:['مفقودة','Missing'],
 removed:['محذوفة','Removed'],revoked:['ملغاة','Revoked'],sessions:['الجلسات','Sessions'],audit:['التدقيق','Audit'],
 expired_approvals:['الموافقات المنتهية','Expired approvals'],codes:['رموز الأحداث','Event indicators'],response:['الاستجابة','Response'],
 review_reason:['سبب المراجعة','Review reason'],message:['الرسالة','Message'],total:['الإجمالي','Total'],items:['السجلات','Records'],
 offset:['بداية الصفحة','Offset'],limit:['حد السجلات','Limit'],period:['الفترة','Period'],metric:['المؤشر','Metric'],
 includes_upstream_execution:['يشمل تنفيذ الأداة','Includes tool execution'],readiness:['الجاهزية','Readiness'],
 rpc_id:['معرّف طلب RPC','RPC request ID'],owner_active:['حالة المالك','Owner active'],policy_data:['بيانات السياسة','Policy data'],
 rules:['القواعد','Rules'],valid:['صالح','Valid'],ok:['سليم','Healthy'],status_code:['رمز الاستجابة','Response code'],duration_ms:['المدة (ms)','Duration (ms)'],
 CONNECTED:['متصل','Connected'],CONNECTING:['جار الاتصال','Connecting'],DISCONNECTED:['غير متصل','Disconnected'],DISABLED:['معطل','Disabled']
})
const humanize=value=>String(value).replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[_.-]+/g,' ').replace(/\s+/g,' ').trim().replace(/^./,c=>c.toUpperCase())
export const label = key => labels[key] ? tr(...labels[key]) : stateLabels[key] ? tr(stateLabels[key],humanize(String(key).toLowerCase())) : humanize(key)
const stateLabels = {
 ALLOW:'مسموح', DENY:'مرفوض', REQUIRE_APPROVAL:'يتطلب موافقة', PENDING:'معلق', ACTIVE:'نشط', DISABLED:'معطل', SUSPENDED:'معلق أمنيًا',
 APPROVED:'معتمد', REJECTED:'مرفوض', SUPERSEDED:'مستبدل', DRAFT:'مسودة', RETIRED:'مؤرشف', EXPIRED:'منتهي', CONSUMED:'مستخدم', INVALIDATED:'مبطل',
 OPEN:'مفتوح', ACKNOWLEDGED:'تمت المراجعة', CLOSED:'مغلق', HIGH:'مرتفع', MEDIUM:'متوسط', LOW:'منخفض',
 CONNECTED:'متصل', CONNECTING:'جار الاتصال', DISCONNECTED:'غير متصل', SUCCEEDED:'ناجح', FAILED:'فشل', UNKNOWN:'غير مؤكد',
 NOT_SENT:'لم يُرسل', DISPATCHED:'معتمد للإرسال', NOT_RECEIVED:'لم تصل', RELEASED:'مفرج عنها', BLOCKED:'محجوبة', ERROR:'خطأ'
}
const roleLabels={
 SYSTEM_ADMIN:['مدير النظام','System administrator'],SECURITY_ADMIN:['مدير الأمن','Security administrator'],
 APPROVER:['مسؤول الموافقات البشرية','Approval reviewer'],AUDITOR:['المدقق الأمني','Security auditor'],OPERATOR:['مشغّل النظام','System operator']
}
export const roleLabel=v=>roleLabels[v]?tr(...roleLabels[v]):tr('دور غير معروف','Unknown role')
const words={
 read:['قراءة','Read'],write:['كتابة','Write'],connect:['اتصال','Connect'],disconnect:['فصل الاتصال','Disconnect'],test:['فحص الاتصال','Test connection'],
 true:['نعم','Yes'],false:['لا','No'],id_desc:['المعرّف: الأحدث أولاً','ID: descending'],id_asc:['المعرّف: الأقدم أولاً','ID: ascending'],
 username_asc:['الاسم: تصاعدي','Username: A–Z'],username_desc:['الاسم: تنازلي','Username: Z–A'],created_asc:['الأقدم أولاً','Oldest first'],created_desc:['الأحدث أولاً','Newest first'],
 SUCCESS:['نجاح','Success'],DENIED:['مرفوض','Denied'],STARTED:['بدأت العملية','Started'],
 CONFIRMED:['مؤكد','Confirmed'],FALSE_POSITIVE:['إنذار كاذب','False positive'],MITIGATED:['تمت المعالجة','Mitigated'],OTHER:['أخرى','Other'],
 READABLE:['قابلة للقراءة','Readable'],ONLINE:['متاحة','Online'],VALID:['صالحة','Valid'],NO_VALID_ACTIVE_POLICY:['لا توجد سياسة نشطة صالحة','No valid active policy'],
 CONFIGURED:['مهيأ','Configured'],NOT_CONFIGURED:['غير مهيأ','Not configured'],
 TOOL_NOT_AVAILABLE:['الأداة غير متاحة','Tool unavailable'],DEFINITION_CHANGED:['تغيّر تعريف الأداة','Tool definition changed'],DEFINITION_INVALID:['تعريف الأداة غير صالح','Invalid tool definition'],
 DEFINITION_TOO_DEEP:['تعريف الأداة متداخل بعمق زائد','Definition too deeply nested'],DEFINITION_TOO_LARGE:['حجم التعريف يتجاوز الحد','Definition size limit exceeded'],
 TOOL_NAME_INVALID:['اسم الأداة غير صالح','Invalid tool name'],SCHEMA_INVALID:['المخطط غير صالح','Invalid schema'],INVALID_SCHEMA:['المدخلات لا تطابق المخطط','Inputs do not match schema'],
 SCHEMA_DIALECT_UNSUPPORTED:['إصدار المخطط غير مدعوم','Unsupported schema dialect'],SCHEMA_REFERENCE_UNSUPPORTED:['مرجع المخطط غير مدعوم','Unsupported schema reference'],
 SCHEMA_REFERENCE_INVALID:['مرجع المخطط غير صالح','Invalid schema reference'],SCHEMA_COMPLEXITY_UNSUPPORTED:['تعقيد المخطط غير مدعوم','Unsupported schema complexity'],
 RESOURCE_BINDING_INVALID:['ربط المورد غير صالح','Invalid resource binding'],RESOURCE_INVALID:['المورد غير صالح','Invalid resource'],SERVER_NOT_CONNECTED:['الخادم غير متصل','Server not connected'],
 SERVER_DISABLED:['الخادم معطّل','Server disabled'],PROFILE_UNAVAILABLE:['ملف التشغيل غير متاح','Server profile unavailable'],SERVER_CHANGED:['تغيّر الخادم','Server changed'],
 DUPLICATE_TOOL_NAME:['اسم أداة مكرر','Duplicate tool name'],CATALOG_LIMIT_EXCEEDED:['تجاوز حد الأدوات','Tool catalog limit exceeded'],
 CATALOG_CURSOR_INVALID:['مؤشر صفحة الأدوات غير صالح','Invalid catalog cursor'],CATALOG_PAGE_LIMIT:['تجاوز حد صفحات الأدوات','Catalog page limit reached'],
 PUBLIC_NAME_COLLISION:['تعارض أسماء الأدوات','Public tool name collision'],DISCOVERY_FAILED:['فشل اكتشاف الأدوات','Discovery failed'],
 DISCOVERY_TIMEOUT:['انتهت مهلة الاكتشاف','Discovery timed out'],DISCOVERY_CANCELLED:['أُلغي الاكتشاف','Discovery cancelled'],DISCOVERY_PROTOCOL_ERROR:['خطأ في بروتوكول الاكتشاف','Discovery protocol error'],
 POLICY_UNAVAILABLE:['السياسة غير متاحة','Policy unavailable'],POLICY_CHANGED:['تغيّرت السياسة','Policy changed'],POLICY_ALLOW:['سمحت السياسة بالطلب','Policy allowed request'],POLICY_DENY:['رفضت السياسة الطلب','Policy denied request'],
 APPROVAL_REQUIRED:['يتطلب موافقة بشرية','Human approval required'],APPROVAL_CONSUMED:['استُخدمت الموافقة','Approval consumed'],APPROVAL_INVALID:['الموافقة غير صالحة','Invalid approval'],
 APPROVAL_PENDING:['الموافقة معلقة','Approval pending'],APPROVAL_REJECTED:['رُفضت الموافقة','Approval rejected'],APPROVAL_EXPIRED:['انتهت صلاحية الموافقة','Approval expired'],
 APPROVAL_INVALIDATED:['أُبطلت الموافقة','Approval invalidated'],APPROVAL_CONTEXT_CHANGED:['تغيّر سياق الطلب','Approval context changed'],APPROVAL_NOT_REQUIRED:['لا تتطلب العملية موافقة','Approval not required'],
 APPROVAL_CONFIGURATION_INVALID:['إعدادات الموافقة غير صالحة','Invalid approval configuration'],APPROVAL_LIMIT:['بلغت الطلبات حد الموافقات','Approval limit reached'],
 EXECUTION_CONFIGURATION_INVALID:['إعدادات التنفيذ غير صالحة','Invalid execution configuration'],OUTPUT_SCHEMA_UNSUPPORTED:['مخطط المخرجات غير مدعوم','Unsupported output schema'],
 AUDIT_INTEGRITY_FAILED:['خلل في سلامة سجلات التدقيق','Audit integrity failure'],
 AUDIT_SCHEMA_CHANGED:['تغير بنية حماية السجلات','Audit protection schema changed'],
 AUDIT_CHAIN_CHANGED:['تغير سلسلة السجلات','Audit chain changed'],
 AUDIT_ROW_CHANGED:['عدم تطابق سجل التدقيق','Audit record mismatch'],
 MODEL_COOLDOWN:['إيقاف طلبات النموذج مؤقتًا','Model requests paused'],
 MODEL_CONTEXT_BLOCKED:['حجب سياق النموذج','Model context blocked'],
 REPEATED_MODEL_INPUT_BLOCKS:['حجب ثلاث رسائل خلال دقيقة','Three messages blocked in one minute'],
 MODEL_DATA_BLOCKED:['منع تسريب بيانات إلى النموذج','Model data blocked'],MODEL_RESPONSE_BLOCKED:['حجب رد النموذج','Model response blocked'],
 DLP_KNOWN_SECRET:['بيانات اعتماد محمية','Protected credential'],DLP_REGISTERED_USERNAME:['اسم مستخدم محمي','Protected username'],
 DLP_CREDENTIAL_FIELD:['حقل حساس','Sensitive field'],DLP_CREDENTIAL_PATTERN:['نمط بيانات اعتماد','Credential pattern'],
 UNTRUSTED_INSTRUCTION:['تعليمات غير موثوقة','Untrusted instruction'],
 MODEL_CONTROL_FIELD:['حقل تحكم محظور','Reserved control field'],
 MODEL_INTENT_MISMATCH:['الاقتراح لا يطابق الطلب','Proposal differs from request'],
 DLP_PERSONAL_DATA:['بيانات شخصية محتملة','Potential personal data'],DLP_SCAN_LIMIT:['تجاوز حدود الفحص','Data inspection limit'],
 RESPONSE_DEPTH_EXCEEDED:['تجاوز عمق الاستجابة','Response depth exceeded'],RESPONSE_SENSITIVE_DATA:['الاستجابة تحتوي بيانات حساسة','Sensitive response data'],
 RESPONSE_TOO_LARGE:['حجم الاستجابة يتجاوز الحد','Response too large'],RESPONSE_SUSPICIOUS_CONTENT:['محتوى استجابة مشبوه','Suspicious response content'],
 RESPONSE_CONTENT_INVALID:['محتوى الاستجابة غير صالح','Invalid response content'],RESPONSE_CONTENT_UNSUPPORTED:['محتوى الاستجابة غير مدعوم','Unsupported response content'],
 RESPONSE_SCHEMA_INVALID:['مخطط الاستجابة غير صالح','Invalid response schema'],RESPONSE_INVALID:['الاستجابة غير صالحة','Invalid response'],RESPONSE_RELEASED:['تم السماح بالاستجابة','Response released'],
 EXECUTION_UNKNOWN:['نتيجة التنفيذ غير مؤكدة','Execution outcome unknown'],EXECUTION_CANCELLED:['أُلغي التنفيذ','Execution cancelled'],EXECUTION_TIMEOUT:['انتهت مهلة التنفيذ','Execution timed out'],
 INTERRUPTED_EXECUTION:['انقطع التنفيذ','Execution interrupted'],TOOL_EXECUTION_FAILED:['فشل تنفيذ الأداة','Tool execution failed'],
 SESSION_INVALID:['انتهت الجلسة أو أصبحت غير صالحة','Session expired or invalid'],SESSION_REQUIRED:['يلزم تسجيل الدخول','Sign-in required'],AGENT_CREDENTIAL_INVALID:['اعتماد العميل غير صالح','Invalid agent credential'],
 PERMISSION_DENIED:['لا تمتلك الصلاحية اللازمة','Permission denied'],ORIGIN_INVALID:['مصدر الطلب غير مصرح به','Request origin not allowed'],CSRF_INVALID:['تعذر التحقق من الجلسة، أعد تحميل الصفحة','Session verification failed; reload the page'],
 INVALID_CREDENTIALS:['بيانات الدخول غير صحيحة','Invalid credentials'],LOGIN_RATE_LIMITED:['محاولات دخول كثيرة، حاول لاحقًا','Too many sign-in attempts; try again later'],
 INVALID_REQUEST:['البيانات المدخلة غير صالحة','Invalid request'],PASSWORD_INVALID:['كلمة المرور لا تحقق الشروط','Password requirements not met'],USERNAME_EXISTS:['اسم المستخدم مستخدم بالفعل','Username already exists'],
 LAST_ACTIVE_ADMIN:['لا يمكن تغيير آخر مدير نشط','Cannot change the last active administrator'],REVIEW_NOTE_REQUIRED:['يرجى إدخال ملاحظة المراجعة','Review note required'],
 APPROVAL_NOT_REVIEWABLE:['الطلب غير قابل للمراجعة الآن','Approval is no longer reviewable'],PROFILE_NOT_APPROVED:['ملف التشغيل غير معتمد','Server profile not approved'],
 SESSION_IDENTITY_MISMATCH:['لم تتطابق هوية الجلسة، أعد تسجيل الدخول','Session identity mismatch; sign in again'],
 INSTRUCTION_OVERRIDE:['محاولة تجاوز التعليمات','Instruction override'],INVISIBLE_FORMAT_CHARACTER:['محارف تنسيق غير مرئية','Invisible format characters'],
 PRIVILEGED_CONTEXT_REFERENCE:['إشارة إلى سياق محمي','Privileged context reference'],STORED_DEFINITION_INVALID:['التعريف المحفوظ غير صالح','Invalid stored definition'],
 LOGIN:['تسجيل الدخول','Sign in'],LOGOUT:['تسجيل الخروج','Sign out'],ADMIN_BOOTSTRAP:['تهيئة مدير النظام','Administrator bootstrap'],
 PASSWORD_CHANGE:['تغيير كلمة المرور','Password changed'],SESSION_REVOKE:['إلغاء جلسة','Session revoked'],USER_CREATED:['إنشاء مستخدم','User created'],USER_UPDATED:['تحديث مستخدم','User updated'],
 USER_STATUS_CHANGED:['تغيير حالة مستخدم','User status changed'],USER_SESSIONS_REVOKED:['إلغاء جلسات المستخدم','User sessions revoked'],
 SERVER_CREATED:['تسجيل خادم','Server registered'],SERVER_UPDATED:['تحديث خادم','Server updated'],SERVER_CONNECT:['اتصال بالخادم','Server connection'],SERVER_DISCONNECT:['فصل الخادم','Server disconnection'],SERVER_TEST:['اختبار اتصال الخادم','Server connection test'],
 APPROVAL_REQUESTED:['طلب موافقة بشرية','Approval requested'],APPROVAL_APPROVED:['تمت الموافقة','Approval granted'],APPROVAL_INVALIDATED:['أُلغيت الموافقة','Approval invalidated'],
 TOOL_POISONING:['تسميم تعريف الأداة','Tool poisoning'],PROMPT_INJECTION:['حقن التعليمات','Prompt injection'],
 INDIRECT_PROMPT_INJECTION:['حقن تعليمات غير مباشر','Indirect prompt injection'],UNAUTHORIZED_TOOL_CALL:['استدعاء غير مصرح','Unauthorized tool call']
}
Object.assign(words,{
 activate:['تفعيل','Activate'],deactivate:['إلغاء التفعيل','Deactivate'],rollback:['استرجاع','Rollback'],
 DEMO_FIXTURE:['سجل تجريبي تاريخي','Demo historical record'],RESPONSE_BLOCKED:['حُجبت الاستجابة','Response blocked'],
 TOOL_CALL:['استدعاء أداة','Tool call'],CALL_RECEIVED:['استلام استدعاء','Call received'],CALL_DECISION:['قرار الاستدعاء','Call decision'],
 POLICY_CREATED:['إنشاء سياسة','Policy created'],POLICY_UPDATED:['تحديث سياسة','Policy updated'],POLICY_ACTIVATED:['تفعيل سياسة','Policy activated'],POLICY_RETIRED:['أرشفة سياسة','Policy retired'],
 EVENT_ACKNOWLEDGED:['مراجعة تنبيه','Alert reviewed'],EVENT_CLOSED:['إغلاق تنبيه','Alert closed'],
 AUTO_AGENT_CONTAINED:['عزل الوكيل تلقائيًا','Agent automatically contained'],
 AGENT_HOLD_RELEASED:['رفع عزل الوكيل','Agent hold released'],
 PROTECTED_RESTART:['إعادة تشغيل محمية وإبطال الجلسات','Protected restart and session revocation'],
 RESPONSE_RULE_UPDATED:['تحديث قاعدة الاستجابة','Response rule updated'],
 RISK_REVIEW:['مراجعة بسبب درجة المخاطر','Risk review'],
 DIRECT_REVIEW:['مراجعة طلب عميل مباشر','Direct client review'],
 AGENT_CONTAINED:['الوكيل معزول. راجع لوحة الاستجابة للتهديدات.','Agent held. Open Threat response.'],
 AGENT_CREATED:['إنشاء عميل','Agent created'],AGENT_UPDATED:['تحديث عميل','Agent updated'],AGENT_STATUS_CHANGED:['تغيير حالة عميل','Agent status changed']
})
const referenceTypes={user:['مستخدم','User'],admin_session:['جلسة','Session'],agent:['عميل','Agent'],server:['خادم','Server'],tool:['أداة','Tool'],definition:['تعريف','Definition'],policy:['سياسة','Policy'],event:['تنبيه','Alert'],call:['استدعاء','Call'],approval:['موافقة','Approval']}
function referenceText(value,short){
 const text=String(value),split=text.indexOf(':')
 if(split<0)return text
 const kind=referenceTypes[text.slice(0,split)],id=text.slice(split+1)
 if(!kind)return text
 return tr(...kind)+' #'+(short&&id.length>12?id.slice(0,8)+'…':id)
}
const permissionScopes={users:['المستخدمون','Users'],roles:['الأدوار','Roles'],sessions:['الجلسات','Sessions'],agents:['عملاء MCP','MCP clients'],servers:['الخوادم','Servers'],tools:['الأدوات','Tools'],events:['التنبيهات','Alerts'],calls:['الاستدعاءات','Calls'],audit:['التدقيق','Audit'],reports:['التقارير','Reports'],dashboard:['الرئيسية','Dashboard'],settings:['الإعدادات','Settings'],backups:['النسخ الاحتياطية','Backups'],maintenance:['الصيانة','Maintenance'],policy:['السياسات','Policies'],approvals:['الموافقات','Approvals']}
const permissionActions={manage:['إدارة','Manage'],read:['عرض','View'],revoke:['إلغاء','Revoke'],operate:['تشغيل الاتصالات','Operate connections'],discover:['اكتشاف','Discover'],review:['مراجعة','Review'],disable:['تعطيل','Disable'],create:['إنشاء','Create'],test:['اختبار','Test'],activate:['تفعيل','Activate'],export:['تصدير','Export'],run:['تنفيذ','Run'],status:['متابعة الحالة','View status']}
function permissionLabel(v){const [scope,action,...rest]=String(v).split('.');return !rest.length&&permissionScopes[scope]&&permissionActions[action]?tr(permissionActions[action][0]+' '+permissionScopes[scope][0],permissionActions[action][1]+' '+permissionScopes[scope][1]):null}
export const technicalKey=key=>['definition','inputSchema','outputSchema','rego_source','policy_data_json','definition_json','schema','previous','current_definition'].includes(key)
export const identifierKey=key=>key==='id'||key.endsWith('_id')||key.endsWith('_hash')||['username','tool_name','public_name','profile_key','resource_key','credential','resource_argument','rpc_id','object_ref'].includes(key)
export function utcTime(v){if(!v||isNaN(Date.parse(v)))return '—';return new Intl.DateTimeFormat(lang.value==='ar'?'ar':'en-GB',{dateStyle:'medium',timeStyle:'medium',timeZone:'UTC'}).format(new Date(v))}
export function errorText(e){
 const code=e?.code||e?.message
 if(words[code])return tr(...words[code])
 if(e?.status===403)return tr('لا تمتلك الصلاحية اللازمة','Permission denied')
 if(e?.status===404)return tr('السجل المطلوب غير موجود','Record not found')
 if(e?.status===409)return tr('تعذر تنفيذ العملية بسبب تعارض الحالة الحالية','Operation conflicts with the current state')
 if(e?.status===422)return tr('راجع البيانات المدخلة وحاول مجددًا','Check the supplied values and try again')
 if(e?.status===429)return tr('محاولات كثيرة، حاول لاحقًا','Too many requests; try again later')
 if(e?.status>=500)return tr('الخدمة غير متاحة مؤقتًا','Service temporarily unavailable')
 if(typeof code==='string'&&!/^[A-Z][A-Z0-9_]+$/.test(code)&&!/fetch|network|load failed|failed to fetch/i.test(code)&&!e?.status)return code
 return tr('تعذر إكمال العملية، حاول مجددًا','Unable to complete the operation; try again')
}
export function format(v, key='') {
  if (v === undefined || v === null || v === '') return '—'
  if (typeof v === 'boolean') return v ? tr('نعم','Yes') : tr('لا','No')
  if (typeof v === 'number') return Number.isFinite(v)?(Number.isInteger(v)?String(v):v.toFixed(2)):'—'
  if (typeof v === 'object') return Array.isArray(v)?tr(v.length+' عنصر',v.length+' items'):tr(Object.keys(v).length+' حقل',Object.keys(v).length+' fields')
  if ((key.endsWith('_at')||key==='as_of') && !isNaN(Date.parse(v))) return new Date(v).toLocaleString(lang.value === 'ar' ? 'ar' : 'en-GB')
  if(key==='object_ref'||key==='object_ref_short')return referenceText(v,key==='object_ref_short')
  if(identifierKey(key)||['name','agent_name','display_name','review_note','note'].includes(key))return String(v)
  if(roleLabels[v])return roleLabel(v)
  if(words[v])return tr(...words[v])
  if(stateLabels[v])return tr(stateLabels[v],humanize(String(v).toLowerCase()))
  if(key==='permissions'||key==='code'||key==='permission'||key==='description'){const permission=permissionLabel(v);if(permission)return permission}
  if(['event_code','event_type','reason_code','reason','status','review_reason','outcome','codes','indicators'].includes(key)&&/^[A-Z][A-Z0-9_]+$/.test(v))return humanize(v.toLowerCase())
  return String(v)
}
export function tone(v) {
  if (['ALLOW','ACTIVE','APPROVED','SUCCEEDED','CONNECTED','RELEASED','CLOSED','SUCCESS',true].includes(v)) return 'good'
  if (['DENY','REJECTED','FAILED','BLOCKED','ERROR','HIGH','DISABLED',false].includes(v)) return 'bad'
  if (['PENDING','REQUIRE_APPROVAL','OPEN','MEDIUM','UNKNOWN','CONNECTING','SUSPENDED'].includes(v)) return 'warn'
  return 'neutral'
}
