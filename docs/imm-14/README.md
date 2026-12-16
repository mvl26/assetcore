# IMM-14 — Giải nhiệm thiết bị

| Mục | Giá trị |
|---|---|
| Khối kiến trúc | D. KHỐI 4 (End-of-life) |
| Đợt triển khai | 3 |
| Owner | PTP Khối 2 + Tổ HC-QLCL & Risk + Nhóm KH-TC |
| Trạng thái docs | In Progress — **MVP vòng 2 + vòng 17 CHỐT để code** (closure-record + gate + danh sách + chi tiết & duyệt server-driven); reconciliation/rollback/dashboard = ROADMAP Đợt 3 |
| Cập nhật | 2026-07-10 |

> **Vòng 2 (2026-06-04):** spec CHỐT cho Cổng "Hồ sơ giải nhiệm" — DocType `Asset Decommission` + gate chặn `Decommissioned` nếu chưa có closure approved + entrypoint FE trên màn asset detail. Chi tiết: [02 §VI](./02_Analysis_Design.md#phần-vi--wave-2-mvp-cổng-hồ-sơ-giải-nhiệm-decommission-closure-gate) · [04 §IX](./04_Backend_Design.md) · [05 §6](./05_API_Specification.md) · [06 §11](./06_Frontend_Design.md). Reuse `transition_asset_status` (services/imm00.py) — KHÔNG viết lại lifecycle event / audit / cancel depreciation.
>
> **Vòng 17 (2026-07-10):** spec CHỐT cho **Màn Chi tiết & DUYỆT biên bản** — route `/decommissions/:id` → `DecommissionDetailView`; `get_decommission` enrich `can_approve` (int 0/1) + `approve_blocked_reason` (VI) từ SoT chung `_evaluate_approvability` (cùng điều kiện `approve_decommission` enforce, KHÔNG duplicate); CTA server-driven (`can_approve===1`, GATE-8/LL-FE-51); drill list → biên bản (supersede ADR-IMM14-LIST-02). Chi tiết: [02 §VIII](./02_Analysis_Design.md) · [04 §X](./04_Backend_Design.md) · [05 §8](./05_API_Specification.md) · [06 §13](./06_Frontend_Design.md) · [07 §VIII](./07_Testing_QA.md). KHÔNG đổi DocType schema / DocPerm / capability map.

> **Vòng 2 — read/list (2026-07-02):** spec CHỐT cho **Danh sách "Biên bản giải nhiệm"** — GET `list_decommissions` (envelope `{data,pagination}`, mirror `list_compliance_findings`) + `DecommissionListView` (`/decommissions`) + sidebar item (module hết vô hình). Read qua **DocPerm** (KHÔNG `ignore_permissions`, ADR-IMM14-LIST-01), invariant count==rows, `responsible_name` = User.full_name (KHÔNG rò email). Chi tiết: [02 §VII](./02_Analysis_Design.md) · [05 §7](./05_API_Specification.md) · [06 §12](./06_Frontend_Design.md).

> Module **đóng vòng đời** asset: phát hành closure record, đối soát asset – kho – kế toán – hồ sơ, xoá/lưu trữ định danh, xử lý dữ liệu bệnh nhân (sanitization), và cập nhật registry sau khi IMM-13 đã đưa thiết bị về trạng thái `pending_decommission`.
>
> **Khác IMM-13 thế nào?** IMM-13 = quyết định *ngừng sử dụng / điều chuyển* (vẫn mở khả năng tái sử dụng nội viện). IMM-14 = đóng vĩnh viễn vòng đời (disposal / donation / sale / trade-in / final archive). Một asset chỉ vào IMM-14 sau khi đã có quyết định chính thức từ IMM-13.

## Tài liệu

- [02 Analysis & Design](./02_Analysis_Design.md) — BA + BPMN + Use Case + NFR
- [03 Diagrams](./03_Diagrams.md) — ERD + Class + Sequence
- [04 Backend Design](./04_Backend_Design.md) — DocType + Workflow + Service
- [05 API Specification](./05_API_Specification.md) — Endpoint + Envelope
- [06 Frontend Design](./06_Frontend_Design.md) — UI/UX + Cascade
- [07 Testing & QA](./07_Testing_QA.md) — Test plan + UAT
- [08 Deployment](./08_Deployment.md) — Deploy + QMS Mapping
- [09 Release](./09_Release.md) — User guide + Trace

## Tham chiếu chéo

- Architecture: `../architecture/Ho_so_kien_truc_IMMIS.md` line 260 (định nghĩa module), line 278 (Đợt 3), line 414 (QC-IMMIS-04 chính sách end-of-life), line 425–430 (QMS doc tree IMM-14).
- WHO HTM: `../WHO/WHO - Decommissioning medical devices.md` §3.1 Decommissioning process, §3.2 Risk auditing & cost, §3.6 Data sanitization, §3.7 Waste management, §3.8 Inventory system & decommissioning report.
- GMDN: `../gmdn/Quyết định 3107_QĐ-BYT.md` (mã GMDN cho việc archive); `../gmdn/Quyết định 69_QĐ-BYT.md` (phân loại A/B/C/D ảnh hưởng cách xử lý cuối đời).
- NĐ98/2021: thanh lý / disposal medical device — yêu cầu hồ sơ chứng minh, biên bản huỷ, chứng từ điều chuyển.
- BA: `../ba/Phase_04_Process_Workflow_Design/01_Workflow_Specification/Workflow_Specification.md` (state machine asset lifecycle), `../ba/Phase_05_QMS_Governance_Design/` (QMS doc tree).

## Module liên quan

- ⬅️ **IMM-13** (Ngừng sử dụng và điều chuyển) — input chính. IMM-14 chỉ kích hoạt khi `asset_status = pending_decommission` và đã có `Decommission Decision` ký duyệt.
- ⬅️ **IMM-05** (Đăng ký, hồ sơ) — thu hồi/archive hồ sơ pháp lý của asset (giấy phép, đăng ký lưu hành, tài liệu kỹ thuật).
- ⬅️ **IMM-15** (Tồn kho phụ tùng) — đối soát phụ tùng tồn của asset (tái sử dụng, thanh lý, huỷ).
- ⬅️ **IMM-09** (Sửa chữa) / **IMM-08** (PM) / **IMM-11** (Calibration) — đóng các work order còn mở trước khi closure.
- ➡️ **IMM-16** (Tuân thủ) — closure record là evidence cho audit.
- ➡️ **IMM-10** (Hậu kiểm) — nếu lý do giải nhiệm là recall/FSCA, đối chiếu hồ sơ.

## Skill build liên quan

- `.claude/skills/assetcore-be-module/SKILL.md` — scaffold service layer 3-tier cho IMM-14.
- `.claude/skills/assetcore-doctype-designer/SKILL.md` — thiết kế `IMM Asset Closure`, `IMM Reconciliation Line`.
- `.claude/skills/assetcore-workflow-builder/SKILL.md` — workflow closure (Draft → Reconciling → Pending Approval → Closed / Cancelled).
- `.claude/skills/assetcore-htm-domain/SKILL.md` — đối chiếu WHO HTM §3.1–§3.8.

---

*Module index — sinh from-scratch 2026-05-10. Cập nhật khi BE scaffold (Đợt 3).*


---

## P1-E4 — Thanh lý, tiêu hủy theo NĐ 186/2025 và thiết bị bức xạ (G8-03, G8-06) · bổ sung 15/12/2026

> Epic E4 trong tài liệu BA 16 yêu cầu P1 của COO (14/12/2026 §5, §11.5). Đợt 4 (04–06/2027). **Spec đã chốt (OQ-E4-01…12 chốt theo đề xuất BA, user duyệt 15/12/2026); chưa code.** Thay workflow một bước của vòng 2/17 bằng workflow pháp lý (tài sản công + rút gọn + cấp trên + bức xạ), giữ DocType `Asset Decommission`, cổng `assert_decommission_gate` và `transition_asset_status`.

| File | Phần P1-E4 |
|---|---|
| [02 Analysis & Design](./02_Analysis_Design.md) | BR-14-09…40, workflow 15 trạng thái, UC-14-E4-01…12, mẫu in PF-E4-01…03, KPI-E4-01…05, ADR-IMM14-E4-01…04 (Accepted), gap G-E4-01…17, **OQ-E4-01…12** |
| [04 Backend](./04_Backend_Design.md) | Trường mới `Asset Decommission`, bảng con `IMM Disposal Authority Rule` + `IMM Disposal Recovered Part`, Hospital Profile, transition T01–T19, hàm service, patch |
| [05 API](./05_API_Specification.md) | Sửa 4 endpoint, thêm 9 endpoint, `allowed_actions` server-driven |
| [06 Frontend](./06_Frontend_Design.md) | Sửa list/detail `views/eol/`, thêm form, gợi ý, hồ sơ gom; nhãn 15 trạng thái |
| [07 Testing](./07_Testing_QA.md) | TC-IMM14-E4-01…05 (nguyên văn COO §5.8) + 06…39, WF-01…03, SEC-01…03 |

Phụ thuộc: Hospital Profile + `working_days` + Service Hold (Đợt 0, đã có); adapter kế toán và `IMM Report Template` (E5, Đợt 3); E6b (`assert_disposable`, `is_owner_return` trong `imm14.py`); E8 (`open_recall`).
