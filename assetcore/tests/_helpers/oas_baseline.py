"""SSoT (Single Source of Truth) cho baseline ĐẾM TUYỆT ĐỐI của OpenAPI surface.

ROOT-CAUSE FIX (2026-07-14 — factory vòng 32 RED). Trước đây cùng MỘT bất biến
(số lượng endpoint = "API surface") bị hardcode magic-number ĐỘC LẬP ở ≥4 file
tripwire test:

    - test_oas_d10_json_params.py   (``len(paths) == N``)
    - test_oas_d12_error_surface.py (``_BASELINE_TOTAL`` + get/post/guest/json_param)
    - test_oas_d15_external_docs.py (``total_endpoints``/``error_responses_typed_count``)
    - test_oas_d17_action_enum.py   (baseline dict ``total_endpoints`` enum-invariant)

Mỗi lần MỘT round thêm 1 endpoint hợp lệ → phải sửa lockstep CẢ 4 file. Bỏ sót
1 file = RED âm thầm (đã xảy ra: commit 979d736 sót off-by-1; và vòng 32 concurrent
rounds thêm 4 endpoint chỉ bump tới 501 trong khi surface thật = 505). Đây là
DESIGN-DEBT đã được ghi nhận trong ledger cũ của d12 với đề xuất "gom baseline về 1
SSoT module dùng chung" — module NÀY hiện thực đề xuất đó.

Bản chất tripwire ĐƯỢC GIỮ NGUYÊN: đây vẫn là literal cứng (KHÔNG derive động từ
``generate_spec``) → mỗi thay đổi API surface VẪN buộc 1 sửa đổi CÓ Ý THỨC + entry
ledger có ngày/lý do. Khác biệt duy nhất: 1 sửa đổi thay vì 4 → triệt tiêu cả LỚP lỗi
"lockstep-drift → silent RED".

⚠️ CẦN [BA]/lead RATIFY (design decision — KHÔNG thuộc quyền BE tự chốt):
  1. Xác nhận ngữ nghĩa tripwire (guard thủ công 1-SSoT) là ĐÚNG-CHỦ-ĐÍCH — thay vì
     chuyển 4 test này sang bất biến-nội-tại thuần (như d8/d11/d13/d14 đang làm:
     ``total_endpoints == len(paths)``) sẽ KHÔNG BAO GIỜ đỏ khi thêm endpoint nhưng
     MẤT khả năng chặn "surface thay đổi ngoài ý muốn" (Hyrum/security review gate).
  2. Nghiệm thu 4 endpoint mới 501→505 (bên dưới) thuộc CONCURRENT ROUNDS khác —
     cần chủ round tương ứng bổ sung doc/test ownership (không thuộc round này).

Bất biến NỘI TẠI (total==len(paths), get+post==total, typed==total, guest<=total)
đã được d8/d11/d13/d14 canh ĐỘNG — module này CHỈ giữ con số tuyệt đối cho tripwire.

RE-VERIFY @source: ``bench --site <site> execute assetcore.api.openapi.generate_spec``
rồi đọc ``x-assetcore-stats``. KHÔNG tin số học — luôn đếm @source sau mỗi thay đổi.

────────────────────────── LEDGER (đếm tuyệt đối) ──────────────────────────
2026-07-01 RE-BASELINE       total=492 get=236 post=256 guest=5 json_param=64
  (hợp nhất 979d736 off-by-1 + 3 web GET: imm00.get_depreciation_by_category,
   imm14.list_decommissions, imm15.get_cycle_count).
2026-07-09 CR-14/15/17 PHOTO 492→495 / post 256→259 / typed 492→495: +3 multipart POST
  imm08.attach_pm_checklist_photo + imm09.attach_repair_checklist_photo +
  imm12.attach_incident_photo (ảnh bằng chứng NĐ98).
2026-07-10 RCA-CTA           495→497 / post 259→261: +2 POST imm12.start_rca + imm12.cancel_rca.
2026-07-10 FCR-CTA           497→498 / post 261→262: +1 POST imm00.transition_firmware_cr.
2026-07-10 COMPETENCY-CTA    498→499 / get  236→237: +1 GET  imm06.get_competency.
2026-07-11 CR-WF-12 REOPEN   499→500 / post 262→263: +1 POST imm12.reopen_incident.
2026-07-12 CR-WF-15-CC       500→501 / post 263→264: +1 POST imm15.recount_cycle_count.
2026-07-14 CONCURRENT-CTA    501→505 / post 264→268 / typed 501→505 (== total):
  +4 POST @whitelist (get/guest/json_param GIỮ — tất cả param str, không parse_json;
   tất cả authed → responses {200,401,403,default}, typed==total bất biến). Thuộc
   concurrent rounds (owner ≠ round 32; xem ⚠️ BA #2):
     • imm06.suspend_competency  (CTA "Đình chỉ năng lực"  — competency write-action)
     • imm06.restore_competency  (CTA "Khôi phục năng lực" — competency write-action)
     • imm12.request_rca         (CTA "Yêu cầu RCA"  — CR-WF-12-RCA-ENTRY BE-land)
     • imm16.start_review        (CTA "Bắt đầu xem xét" — CR-WF-16-FIND, Open→Under Review)
  RE-VERIFY @source: total=505 get=237 post=268 guest=5 typed=505 json_param=64.
2026-07-15 CR-WF-03-AVL-COND  505→506 / post 268→269 / typed 505→506 (== total):
  +1 POST @whitelist imm03.set_avl_conditional (CTA "Cấp/Hạ Conditional" — Draft→Conditional
   submit + Approved→Conditional db.set_value; đóng hidden-CTA-câm). Endpoint LEGIT đầy đủ:
   FE (api/imm03.ts + store + avlCtaGating.test.ts) · BE (_set_avl_conditional LL-BE-62 +
   test_imm03.py::TestAvlConditional) · Core Doc IMM-03 (02/04/05/06/07). Concurrent round
   thêm endpoint+FE+test+docs NHƯNG bỏ sót bump SSoT này → lockstep-drift RED (chính LỚP lỗi
   module này sinh ra để giảm; xem ⚠️ BA #1 về đề xuất intrinsic-invariant triệt tiêu tận gốc).
   params name/condition_notes đều str (không parse_json) + authed → get/guest/json_param GIỮ.
  RE-VERIFY @source: total=506 get=237 post=269 guest=5 typed=506 json_param=64.
2026-07-15 F8-DUE-PM-SCHEDULES 506→507 / get 237→238 / typed 506→507 (== total):
  +1 GET @whitelist imm08.get_due_pm_schedules (mobile F8 "Nhắc việc" / CR-28b — liệt kê
   lịch PM đến hạn trong N ngày; DocPerm-governed read, params days/limit đều int → không
   parse_json, không guest). Endpoint LEGIT đầy đủ: BE service+api (test_imm08.py::
   TestDuePmSchedules) — imm08 round bump test_mobile_oas + oas_baseline COMMENT nhưng bỏ
   sót bump SỐ TOTAL/GET này → lockstep-drift RED d10/d12/d15/d17 (đúng LỚP lỗi guard sinh
   ra để bắt). get/guest/json_param GIỮ (chỉ +1 GET authed → typed==total bất biến).
  RE-VERIFY @source: total=507 get=238 post=269 guest=5 typed=507 json_param=64.
2026-07-16 APPROVAL-INBOX-CR32 507→508 / get 238→239 / typed 507→508 (== total):
  +1 GET @whitelist imm00.get_pending_approvals_inbox (inbox gộp "Phiếu chờ tôi duyệt"
   xuyên module: imm04 commissioning pending_approver==session user + imm00 transfer
   'Pending Approval' [cap commissioning.submit] + imm15 allocation 'Requested'
   [cap inventory.submit]; session-scoped signature **_ignore — 0 param, không
   parse_json, không guest → get/guest/json_param GIỮ nguyên trừ +1 GET). Endpoint
   LEGIT đầy đủ: BE service+api (tests/test_imm00_approvals_inbox.py
   TC-BE-1..5) · mobile OAS mirror +1 path getPendingApprovalsInbox (test_mobile_oas
   CR-32) · FE /approvals/pending đổi nguồn sang endpoint gộp.
  RE-VERIFY @source: total=508 get=239 post=269 guest=5 typed=508 json_param=64.
2026-07-18 IMM10-RECALL-CR26 508→509 / get 239→240 / typed 508→509 (== total):
  +1 GET @whitelist imm10.check_asset_recall (tra cứu Recall/FSCA của 1 asset theo
   token/asset — params str query, allow_guest=False, không parse_json, không guest
   → post/guest/json_param GIỮ nguyên trừ +1 GET). Endpoint LEGIT đầy đủ: DocType
   IMM Recall Notice + BE service+api (assetcore/api/imm10.py, services/imm10.py) ·
   test_imm10.py · mobile OAS mirror path checkAssetRecall (test_mobile_oas CR-26).
   Round-1 né bump (coi imm10 = "contract phiên khác"); IMM-10 nay là phần hợp lệ của
   tree → lockstep-sync SỐ @source để d10/d12/d15/d17 khỏi RED-drift.
  RE-VERIFY @source: total=509 get=240 post=269 guest=5 typed=509 json_param=64.
2026-07-21 ISS-002-SET-PASSWORD 509→511 / post 269→271 / guest 5→7 / typed 509→511:
  +2 POST @whitelist(allow_guest=True) auth.verify_password_key + auth.set_password_with_key
   — màn tự đặt mật khẩu của UI AssetCore (/assetcore/set-password) thay form
   /update-password của Frappe desk; user CHƯA có mật khẩu nên KHÔNG thể authed ⇒ bề
   mặt guest tăng có CHỦ ĐÍCH 5→7 (ledger D11 `_EXPECTED_GUEST_TAILS` cập nhật cùng).
   Bảo mật bù lại: key sha256 một-lần + hết hạn theo System Settings + rate_limit
   ip_based + thông điệp lỗi không enumeration. params key/new_password đều str
   (không parse_json) → json_param GIỮ; không GET mới → get GIỮ. Endpoint LEGIT đầy đủ:
   BE api/auth.py · tests/test_imm00_set_password.py · FE SetPasswordView.vue
   (+ SetPasswordView.test.ts) · email chào mừng trỏ link vào UI AssetCore.
  RE-VERIFY @source: total=511 get=240 post=271 guest=7 typed=511 json_param=64.
2026-07-22 CORE-REFINEMENT-CONN 511→512 / get 240→241 / typed 511→512 (== total):
  +1 GET @whitelist connections.get_connections(doctype, name) — endpoint CHUNG trả
   "bản ghi liên quan" cho MỌI doctype, đọc cùng SSoT với tab Connections của Desk
   (``Meta.get_dashboard_data`` → ``<doctype>_dashboard.py::get_data()``). Thay cho
   việc mỗi màn chi tiết tự viết API liên kết riêng (33 màn = 33 chỗ khai trùng).
   params doctype/name đều str (không parse_json) → json_param GIỮ 64; authed →
   responses {200,401,403,default} ⇒ typed==total GIỮ; không POST mới → post GIỮ.
   Tag cross-cut MỚI "Bản ghi liên quan" (khai trong `_CROSSCUT_TAG_MAP` +
   `_TAG_LABEL_VI`, có mô tả VI → D9-TAGS không leak raw-slug). Endpoint LEGIT đầy đủ:
   BE api/connections.py · tests/test_connections.py (11 TC) · guard
   tests/test_doctype_connectivity.py · SPEC/PLAN docs/architecture/.
  RE-VERIFY @source: total=512 get=241 post=271 guest=7 typed=512 json_param=64.
2026-07-23 FILES-UPLOAD-ATTACHMENT 512→513 / post 271→272 / typed 512→513: +1 POST
  files.upload_attachment (SSoT tải tệp đính kèm dùng chung cho MỌI field Attach/Attach
  Image — memory file_attachment_upload_ssot). POST-only @frappe.whitelist(methods=["POST"]),
  allow_guest=False; 4 param str (doctype/fieldname/docname/parent_doctype) đều KHÔNG
  parse_json ⇒ get/guest/json_param GIỮ (241/7/64); authed → responses {200,401,403,default}
  ⇒ typed==total GIỮ. Tag cross-cut MỚI "Tệp đính kèm" khai trong `_CROSSCUT_TAG_MAP` +
  `_TAG_LABEL_VI` (có mô tả VI → D9-TAGS không leak raw-slug 'files'). Endpoint LEGIT đầy đủ:
  BE api/files.py · tests/test_attachment_upload.py · hook File-orphan · FE FileUploadField.vue
  (memory file_attachment_upload_ssot). Trước fix: generate_spec() RAISE KeyError 'files chưa
  map canonical tag' (fail-fast T4) ⇒ toàn bộ OAS test surface đỏ; nay khai tag → xanh.
  RE-VERIFY @source: total=513 get=241 post=272 guest=7 typed=513 json_param=64.
2026-07-28 IMM11-RESCHEDULE-CALIBRATION 513→514 / post 272→273 / typed 513→514: +1 POST
  imm11.reschedule_calibration (AC-CR-86 / BR-11-19) — đường HỢP LỆ DUY NHẤT để đổi
  `scheduled_date`: `update_calibration` từ chối tường minh khoá đó (BR-11-20, `_UPDATE_ALLOWED`)
  nên trước đó người dùng buộc phải hủy + tạo lại phiếu ⇒ đẻ phiếu `Cancelled` rác vào hồ sơ
  NĐ98 và mất lịch sử. POST-only @frappe.whitelist(methods=["POST"]), allow_guest=False;
  3 param str (name/new_date/reason) đều KHÔNG parse_json ⇒ get/guest/json_param GIỮ
  (241/7/64); authed → responses {200,401,403,default} ⇒ typed==total GIỮ. KHÔNG tag
  cross-cut mới (dùng lại tag IMM-11 sẵn có) ⇒ D9-TAGS không đổi. Cap-gate
  `calibration.write` đặt ở SERVICE (`_require_cal_reschedule_cap`) chứ KHÔNG `rbac.require`
  ở handler ⇒ 403 đi TRONG envelope (HTTP-200) và đường gọi thẳng service cũng bị chặn
  (một đường gate DUY NHẤT — ADR-IMM11-12). Endpoint LEGIT đầy đủ: BE api/imm11.py:131 →
  services/imm11.py:1217 · tests/test_imm11.py (136 TC) + tests/test_mobile_oas.py class
  TestMobileRescheduleCalibrationContract (cr86_a..i) · OAS op `rescheduleCalibration`
  (paths 109→110, schemas 287→290, parameters GIỮ 38) · FE calibrationRescheduleCta.test.ts ·
  docs/imm-11/04,05,07. LÝ DO ledger vào MUỘN: endpoint land ở BE Bước-4 (2026-07-27 18:23)
  và chỉ 2/3 bộ đếm SSoT được bồi (test_mobile_oas 1024 · test_mobile_docset 1167/1193),
  BỎ SÓT oas_baseline ⇒ 6 TC đỏ ở 5 module d9/d10/d12(×2)/d15/d17 (LL-TEST-27: sửa SSoT
  introspect-được PHẢI chạy LẠI MỌI suite assert nó).
  RE-VERIFY @source 2026-07-28 (generate_spec() LIVE trên site miyano):
  total=514 get=241 post=273 guest=7 typed=514 json_param=64.
2026-12-14 IMM03-SAVE-DECISION-ITEMS 514→515 / post 273→274 / json_param 64→65 / typed 514→515:
  +1 POST imm03.save_decision_items (BR-03-TT57, hotfix E6a — phân nhóm TBYT theo TT 57/2025/TT-BYT
  cho gói thầu có kế hoạch LCNT duyệt từ 01/01/2027). POST-only @frappe.whitelist(methods=["POST"]),
  allow_guest=False; param `items` qua parse_json ⇒ json_param +1; `name` str. Cap-gate
  `rbac.require("procurement.write")` ở handler. authed → responses {200,401,403,default} ⇒
  typed==total GIỮ. Dùng lại tag IMM-03 ⇒ D9-TAGS không đổi. Endpoint LEGIT: BE api/imm03.py →
  services/imm03.save_decision_items · tests/imm03/test_imm03_tt57.py · docs/imm-03/04 §VII.2.0.
  RE-VERIFY @source 2026-12-14 (generate_spec() LIVE trên site assetcore-p1.localhost):
  total=515 get=241 post=274 guest=7 typed=515 json_param=65.
2026-12-15 P1-E1-EM-SCORING 515→525 / get 241→246 / post 274→279 / json_param 65→70 / typed 515→525:
  +10 @whitelist (P1-E1 / NT-12 — phân loại TTBYT A–D + chấm điểm EM, docs/imm-05 & imm-08 §P1-E1):
     GET  imm05.get_device_class_register (filters → parse_json)
     GET  imm08.list_em_scorings (filters → parse_json) · imm08.get_em_scoring
     GET  imm08.get_ipm_program_report (filters → parse_json) · imm08.get_pm_interval_preview
     POST imm08.create_em_scoring (data → parse_json) · imm08.update_em_scoring (data → parse_json)
     POST imm08.submit_em_scoring · imm08.approve_em_scoring · imm08.return_em_scoring
  Mutating gate `rbac.require("pm.write")` ở handler + workflow role (PM User/PM Manager). Không
  guest ⇒ typed==total GIỮ. Endpoint LEGIT: services/em_scoring.py + services/device_class.py ·
  tests/imm08/test_em_scoring.py · tests/imm05/test_e1_device_class.py · docs/imm-05,imm-08 05.
  RE-VERIFY @source 2026-12-15 (generate_spec() LIVE trên site assetcore-s1.localhost):
  total=525 get=246 post=279 guest=7 typed=525 json_param=70.
2026-12-15 P1-E2-INSPECTION 515→527 / get 241→248 / post 274→279 / json_param 65→69 / typed 515→527:
  +12 endpoint IMM-11 Kiểm định (docs/imm-11/04 §P1-E2.6): GET list_inspections · get_inspection ·
  get_asset_inspection_status · list_regulations · get_inspection_plan · get_roadmap_progress ·
  get_inspection_kpis (+7) · POST create_inspection · update_inspection · transition_inspection ·
  cancel_inspection · save_regulation (+5). parse_json: list_inspections.filters ·
  update_inspection.data · transition_inspection.data · save_regulation.data (+4). Không guest;
  authed → responses {200,401,403,default} ⇒ typed==total GIỮ. Dùng lại tag IMM-11 ⇒ D9-TAGS GIỮ.
  BE api/imm11.py → services/inspection.py · tests/imm11/test_imm11_inspection*.py.
  RE-VERIFY @source 2026-12-15 (generate_spec() LIVE trên site assetcore-s3.localhost):
  total=527 get=248 post=279 guest=7 typed=527 json_param=69.
2026-12-15 P1-E5-NORM  515→526 / get 241→248 / post 274→278 / json_param 65→68 / typed 515→526:
  +10 imm01 (định mức TT 10/2026/TT-BYT, docs/imm-01/05 §P1-E5 N-01…N-09): GET list_equipment_types,
  list_norms, get_norm, evaluate_needs_request, get_norm_status_report, export_norm_public;
  POST save_equipment_type, create_norm, update_norm (payload qua parse_json ⇒ json_param +3),
  transition_norm. +1 imm02 GET get_placement_terms (BR-02-17). Mọi endpoint authed, cap-gate
  `rbac.require("norm.*"/"needs.read"/"asset.read"/"spec.read")` ⇒ typed==total GIỮ.
  RE-VERIFY @source 2026-12-15 (generate_spec() LIVE trên site assetcore-p1.localhost):
  total=526 get=248 post=278 guest=7 typed=526 json_param=68.
2026-12-15 MERGE P1 E1+E2+E5 (cộng dồn 10+12+11): total=548 get=260 post=288 guest=7
  typed=548 json_param=77.
2026-12-15 P1-E6b-PLACED  548→557 / get 260→263 / post 288→294 / json_param 77→81 / typed 548→557:
  +9 imm03 (thiết bị đặt, mượn, thuê — docs/imm-03/05 §P1-E6b P-01…P-08): GET list_placed_agreements,
  get_placed_agreement, get_placed_equipment_report (+3); POST create_placed_agreement,
  update_placed_agreement, transition_placed_agreement, attach_asset_to_agreement,
  record_agreement_volume, transfer_agreement_to_hospital (+6). parse_json: list_placed_agreements.filters ·
  create_placed_agreement.payload · update_placed_agreement.payload · transfer_agreement_to_hospital.values
  (+4). Không guest; authed ⇒ typed==total GIỮ. Dùng lại tag IMM-03 ⇒ D9-TAGS GIỮ.
  +1 imm03 (P1 security hardening — BR-03-21 bốn mắt): POST confirm_agreement_handover (kế toán
  xác nhận giá trị chuyển giao ở bước riêng, thay cờ accountant_confirmed client tự khai).
  parse_json: confirm_agreement_handover.values (+1); không guest; tag IMM-03 GIỮ.
2026-12-15 P1-E8-RECALL 548→561 / get 260→265 / post 288→296 / json_param 77→83 / typed 548→561:
  +13 endpoint IMM-10 Thu hồi (docs/imm-10/05 §P1-E8): GET list_recall_notices · get_recall_notice ·
  list_recall_actions · get_recall_result_report · get_open_recalls_widget (+5) · POST
  create_recall_notice · update_recall_notice · import_recall_serials · run_recall_match ·
  transition_recall_notice · add_recall_action · update_recall_action · block_recall_action (+8).
  parse_json: list_recall_notices.filters · create/update/transition_recall_notice.data ·
  list_recall_actions.filters · update_recall_action.data (+6). Không guest; authed cap-gate
  `rbac.require("recall.*")` ⇒ typed==total GIỮ. Tag IMM-10 đã có (check_asset_recall).
  BE api/imm10.py → services/recall.py · tests/imm10/test_recall_e8.py.
  RE-VERIFY @source 2026-12-15 (generate_spec() LIVE trên site assetcore-s3.localhost, cap-set
  v123.be1bb65c2f16): total=561 get=265 post=296 guest=7 typed=561 json_param=83.
  GỘP E6b + bảo mật (558/263/295/82) với E8 (+13: get +5, post +8, json_param +6)
  ⇒ 571 / get 268 / post 303 / json_param 88 / typed 571.
2026-12-15 P1-E3-STOCKTAKE  557→578 / get 263→274 / post 294→304 / json_param 81→89 / typed 557→578:
  +21 imm05 (kiểm kê + hồ sơ tài sản bị mất + BC-15, docs/imm-05/05 §P1-E3 S-01…S-13, L-01…L-04,
  R-01…R-03): GET list_stocktakes, get_stocktake, list_stocktake_lines, get_stocktake_minutes,
  export_stocktake_discrepancies, get_location_rate_trend, list_loss_cases, get_loss_case,
  get_public_asset_report, export_public_asset_report, list_report_templates (+11); POST create_stocktake,
  update_stocktake, transition_stocktake, scan_stocktake_asset, record_stocktake_surplus,
  mark_unchecked_missing, resolve_stocktake_line, approve_line_adjustment, update_loss_case,
  transition_loss_case (+10). parse_json: list_stocktakes.filters · create_stocktake.payload ·
  update_stocktake.payload · list_stocktake_lines.filters · record_stocktake_surplus.payload ·
  resolve_stocktake_line.payload · list_loss_cases.filters · update_loss_case.payload (+8).
  Không guest; authed ⇒ typed==total GIỮ. Dùng lại tag IMM-05 ⇒ D9-TAGS GIỮ.
2026-12-16 GỘP E8 (571/268/303/88) với P1-E3 (+21 / get +11 / post +10 / json_param +8)
  ⇒ 592 / get 279 / post 313 / json_param 96 / guest 7 / typed 592.
2026-12-15 P1-E7-DONATION  557→569 / get 263→269 / post 294→300 / json_param 81→88 / typed 557→569
  (generate_spec() LIVE trên assetcore-s1.localhost): +12 api/donation.py (docs/imm-04/05 §P1-E7):
  GET list_donation_offers, get_donation_offer, preview_donation_rules, list_donation_templates,
  get_donation_print, get_annual_donation_report (+6); POST create/update_donation_offer,
  answer_donation_criteria, transition_donation_offer, cancel_donation_offer, save_donation_template (+6).
  Tag cross-cut mới "Tiếp nhận tài trợ" (D9-TAGS 11→12). Không guest ⇒ typed==total GIỮ.
2026-12-16 GỘP (E8+E3: 592/279/313/96) với P1-E7 (+12 / get +6 / post +6 / json_param +7)
  ⇒ 604 / get 285 / post 319 / json_param 103 / guest 7 / typed 604.
2026-12-15 P1-E4-DISPOSAL 548→557 / get 260→265 / post 288→292 / json_param 77→81 / typed 548→557:
  +9 endpoint IMM-14 Xử lý tài sản (docs/imm-14/05 §P1-E4): GET preview_disposal_rules ·
  list_disposal_candidates · get_dossier_print · get_disposal_proceeds_register ·
  get_disposal_deadline_widget (+5) · POST update_decommission · transition_decommission ·
  bulk_transition_decommissions · cancel_decommission (+4). parse_json: approve_decommission.values
  (param optional mới, One-Version) · update/transition/bulk .values (+4). Không guest; cap-gate
  `rbac.require("disposal.*")` ⇒ typed==total GIỮ. Dùng lại tag IMM-14 ⇒ D9-TAGS GIỮ.
2026-12-16 GỘP (E8+E3+E7: 604/285/319/103) với P1-E4 (+9 / get +5 / post +4 / json_param +4)
  ⇒ 613 / get 290 / post 323 / json_param 107 / guest 7 / typed 613.
2026-12-15 P1-E5-FINANCE 557→573 / get 263→273 / post 294→300 / json_param 81→84 / typed 557→573:
  +16 namespace MỚI api/finance.py (docs/imm-00/05 §P1-E5 F-01…F-14): GET get_asset_tco,
  list_cost_entries, get_tco_report, get_source_costs, list_wear_rate_rules,
  get_public_asset_declaration, get_accounting_status, list_accounting_postings,
  get_reconciliation, list_accounting_mappings (+10); POST create_manual_cost_entry,
  set_source_costs, save_wear_rate_rule, change_asset_wear_rule, retry_posting,
  save_accounting_mapping (+6). parse_json: set_source_costs.costs · save_wear_rate_rule.payload ·
  save_accounting_mapping.payload (+3). Không guest. Tag cross-cut MỚI 'Tài chính tài sản'
  (D9 12 cross-cut, D15 27 tag).
2026-12-16 GỘP (E8+E3+E7+E4: 613/290/323/107) với P1-E5 (+16 / get +10 / post +6 / json_param +3)
  ⇒ 629 / get 300 / post 329 / json_param 110 / guest 7 / typed 629.
2026-12-16 P1 #18 E4-PRINT-PDF 629→630 / get 300→301 / typed 629→630: +1 GET
  imm14.download_dossier_pdf (tệp PDF mẫu 01/TSC-XLTS, 02/TSC-BBGN, báo cáo ngừng sử dụng;
  mẫu đọc từ IMM Report Template). Không guest, không parse_json; cap-gate disposal.read ⇒
  typed==total GIỮ. Dùng lại tag IMM-14 ⇒ D9-TAGS GIỮ.
2026-12-16 E4 contract_ref FE 630→631 / get 301→302 / typed 630→631: +1 GET
  imm14.search_contract_refs (tìm AC Purchase / IMM Procurement Decision cho gói thầu /
  hợp đồng — BR-14-32). Không guest, không parse_json; cap-gate decommission.read.
2026-12-16 E4 phụ tùng thu hồi 631→633 / get 302→303 / post +1 / typed 631→633: +1 GET
  imm14.list_parts_receipt_warehouses, +1 POST imm14.create_parts_receipt (BR-14-16 — chọn
  kho khi khoa có nhiều kho). Không guest, không parse_json; cap-gate decommission.read
  (+ inventory.create ở service).
2026-12-16 #19-REPORT-PRINT 633→635 / get 303→305 / typed 633→635 (sau gộp E4 follow-ups):
  +2 GET cơ chế mẫu in chung qua IMM Report Template (services/shared/report_print.py):
  imm11.get_inspection_log_print (Sổ theo dõi kiểm định, P1-E2) · imm10.get_recall_print
  (DS thiết bị bị ảnh hưởng theo khoa / Báo cáo kết quả thu hồi, P1-E8). Param đều str
  (không parse_json), không guest, cap-gate inspection.read / recall.read ⇒ typed==total GIỮ.
  Dùng lại tag IMM-11 / IMM-10 ⇒ D9-TAGS GIỮ.
2026-12-16 P1-FOLLOWUPS 629→631 / get 300→301 / post 329→330 / json_param 110→111 / typed 629→631:
  −1 GET finance.get_public_asset_declaration (BC-15 hợp nhất về imm05.get_public_asset_report,
  route FE cũ chuyển redirect). +1 GET imm00.get_hospital_profile · +1 POST
  imm00.update_hospital_profile (payload → parse_json, json_param +1) — màn "Hồ sơ bệnh viện",
  cap hospital_profile.read/write. +1 GET imm03.get_tt57_grouping_report (báo cáo "Phân nhóm TT 57
  theo gói thầu", cap procurement.read). Không guest; tag giữ nguyên (namespace imm00/imm03 sẵn có).
2026-12-16 P1-#11 WEAR-IMPORT 631→633 / get 301→302 / post 330→331 / typed 631→633:
  +1 POST finance.import_wear_rate_rules (nhập bảng tỷ lệ TT 141 Phụ lục 1 từ Excel, content base64,
  dry_run) · +1 GET finance.download_wear_rate_template (file mẫu, không có số). Cap
  accounting.configure; không parse_json ⇒ json_param GIỮ; không guest; tag 'Tài chính tài sản' sẵn có.
2026-12-16 P1-#17 PUBLIC-DISCLOSURE 633→635 / get 302→304 / typed 633→635:
  +2 GET imm05.get_public_disclosure_report · imm05.export_public_disclosure_report (công khai tài sản
  công NĐ 186/2025 Đ104–Đ105: hình thành · sử dụng · xử lý; cap stocktake.read | cost.read như BC-15).
  Param str ⇒ json_param GIỮ; không guest; tag IMM-05 sẵn có.
2026-12-16 GỘP follow-ups (E4 + E2/E8: 635/305/330/110) với hồ sơ/tài chính (+6 / get +4 / post +2 /
  json_param +1) ⇒ 641 / get 309 / post 332 / json_param 111.
2026-12-29 GIAO DIỆN THEO VAI TRÒ 641→676 / get 309→325 / post 332→351 / json_param 111→120:
  +1 GET dashboard.get_my_day (màn «Hôm nay») · module mới daily_check 3 GET 3 POST · radiation 2/2 ·
  planning 3/6 · supplier_portal 3/3 · finance +3/3 (hạn mức, duyệt chi) · notifications +1/2 (Zalo).
  9 POST nhận JSON. Không guest. Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md.
─────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

# Số lượng operation (path×verb; mỗi path AssetCore = 1 verb) trong spec.
BASELINE_TOTAL: int = 676
# GET operation (bare @whitelist → mọi verb → coi GET; đọc dữ liệu).
BASELINE_GET: int = 325
# POST operation (@whitelist(methods=["POST"]) → mutating write-action).
BASELINE_POST: int = 351
# guest operation (allow_guest=True → security==[]). Bề mặt guest THẬT bất biến.
BASELINE_GUEST: int = 7
# json_param operation-param dùng parse_json (JSON-string query param).
BASELINE_JSON_PARAM: int = 120
# error_responses_typed_count == total: mọi op authed có ≥1 status 4xx (401/403)
# + guest op có 403 → typed == total (bất biến "mọi op có error contract điển hình").
BASELINE_TYPED: int = BASELINE_TOTAL
