export const roles=['SYSTEM_ADMIN','SECURITY_ADMIN','APPROVER','AUDITOR','OPERATOR']
export const decisions=['ALLOW','DENY','REQUIRE_APPROVAL','PENDING']
export const execution=['NOT_SENT','DISPATCHED','SUCCEEDED','FAILED','UNKNOWN']
export const responses=['NOT_RECEIVED','RELEASED','BLOCKED','ERROR']
export const approvalStates=['PENDING','APPROVED','REJECTED','EXPIRED','CONSUMED','INVALIDATED']
export const toolStates=['ACTIVE','PENDING','SUSPENDED','DISABLED']
export const reasonStates=['CONFIRMED','FALSE_POSITIVE','MITIGATED','OTHER']
export const field=(key,type='text',options=undefined,extra={})=>({key,type,options,...extra})
const dateFields=[field('start','datetime-local'),field('end','datetime-local')]
export const callCols=['id','agent_id','tool_name','action','decision','execution_status','response_status','reason_code','processing_ms','created_at']
export const eventCols=['id','event_type','severity','review_status','call_id','definition_id','reviewer_id','created_at']
export const auditCols=['id','event_code','user_id','agent_id','call_id','object_ref','outcome','created_at']
export const definitionCols=['id','version_no','definition_hash','review_status','integrity_valid','discovered_at','reviewer_id','reviewed_at']
export const listConfig={
 users:{cols:['id','display_name','username','role','is_active','created_at'],filters:[field('search'),field('role','select',roles),field('active','select',['true','false']),field('sort','select',['id_desc','id_asc','username_asc','username_desc','created_asc','created_desc'])]},
 agents:{cols:['id','name','owner_id','is_active','owner_active','credential_valid','expires_at','created_at'],filters:[field('search')]},
 servers:{cols:['id','name','profile_key','protocol_version','is_enabled','connection_state','profile_available','last_seen_at'],filters:[]},
 tools:{cols:['id','name','public_name','server_id','status','created_at'],filters:[field('search'),field('server_id','number'),field('status','select',toolStates)]},
 calls:{cols:callCols,filters:[...dateFields,field('agent_id','number'),field('tool_name'),field('decision','select',decisions),field('execution_status','select',execution),field('response_status','select',responses)]},
 events:{cols:eventCols,filters:[...dateFields,field('severity','select',['HIGH','MEDIUM','LOW']),field('review_status','select',['OPEN','ACKNOWLEDGED','CLOSED']),field('event_type'),field('call_id')]},
 decisions:{cols:callCols,filters:dateFields},
 policies:{cols:['id','version_no','policy_hash','status','author_id','created_at','activated_at'],filters:[]},
 approvals:{cols:['id','agent_name','tool_name','action','status','created_at','expires_at','reviewer_id'],filters:[field('status','select',approvalStates),field('agent_id','number')]},
 audit:{cols:auditCols,filters:[...dateFields,field('user_id','number'),field('agent_id','number'),field('call_id'),field('event_code'),field('outcome')]},
 discovery:{cols:['id','name','public_name','server_id','status','created_at'],filters:[field('server_id','number'),field('status','select',toolStates),field('search')]},
 reports:{cols:['id','name','calls','allowed','denied','requires_approval','succeeded','blocked'],filters:dateFields},
 account:{cols:['id','expires_at','revoked_at','active','current'],filters:[]}
}
export const tabNames={
 dashboard:[],users:[['users','المستخدمون','Users'],['roles','الأدوار','Roles'],['permissions','الصلاحيات','Permissions']],
 discovery:[['catalog','الأدوات المكتشفة','Discovered tools'],['pending','قيد المراجعة','Pending review'],['suspended','المعلقة أمنيًا','Suspended tools'],['discover','اكتشاف خادم','Discover server'],['history','السجل','History']],
 decisions:[['allowed','المسموحة','Allowed'],['denied','المرفوضة','Denied'],['pending','تتطلب موافقة','Approval required']],
 reports:[['security','الأمن','Security'],['performance','الأداء','Performance'],['decisions','القرارات','Decisions'],['tools','الأدوات','Tools'],['agents','العملاء','Agents']],
 settings:[['limits','الحدود الأمنية','Security limits'],['auth','المصادقة والموافقة','Authentication'],['retention','الاحتفاظ','Retention'],['backups','النسخ الاحتياطي','Backups'],['health','الصحة','Health'],['appearance','المظهر','Appearance']],
 account:[['profile','الحساب','Profile'],['sessions','الجلسات','Sessions']]
}
export const detailTabs={
 users:[['overview','المعلومات','Overview'],['sessions','الجلسات','Sessions']],
 agents:[['overview','المعلومات','Overview'],['activity','النشاط','Activity']],
 servers:[['overview','المعلومات','Overview'],['tools','الأدوات','Tools']],
 tools:[['overview','المعلومات','Overview'],['metadata','البيانات الوصفية','Metadata'],['schemas','المخططات','Schemas'],['versions','التعريفات','Definitions'],['integrity','السلامة','Integrity']],
 calls:[['overview','المعلومات','Overview'],['validation','التحقق والسياسة','Validation'],['response','التنفيذ والنتيجة','Response'],['timeline','التتبع','Timeline']],
 policies:[['overview','المعلومات والقواعد','Overview & rules'],['rules','القواعد','Rules'],['rego','Rego','Rego'],['versions','الإصدارات','Versions']],
 definition:[['overview','التعريف','Definition'],['schemas','المخططات','Schemas'],['compare','المقارنة','Compare']]
}
export const settingKeys={limits:['max_request_bytes','max_definition_bytes','max_response_bytes','max_json_depth','policy_timeout_seconds','tool_timeout_seconds'],auth:['admin_session_ttl_seconds','agent_credential_ttl_seconds','approval_ttl_seconds'],retention:['retention_days','expired_session_retention_days'],backups:['daily_backup_count']}
export const settingNames={
 max_request_bytes:['حجم الطلب (بايت)','Request bytes'],max_definition_bytes:['حجم التعريف (بايت)','Definition bytes'],max_response_bytes:['حجم الاستجابة (بايت)','Response bytes'],max_json_depth:['عمق JSON','JSON depth'],policy_timeout_seconds:['مهلة OPA (ثانية)','OPA timeout (seconds)'],tool_timeout_seconds:['مهلة التنفيذ (ثانية)','Tool timeout (seconds)'],admin_session_ttl_seconds:['صلاحية الجلسة (ثانية)','Session TTL (seconds)'],agent_credential_ttl_seconds:['صلاحية الاعتماد (ثانية)','Credential TTL (seconds)'],approval_ttl_seconds:['صلاحية الموافقة (ثانية)','Approval TTL (seconds)'],retention_days:['الاحتفاظ بالسجلات (يوم)','Retention (days)'],expired_session_retention_days:['الاحتفاظ بالجلسات (يوم)','Expired session retention (days)'],daily_backup_count:['عدد النسخ المحتفظ بها','Snapshots retained']
}
