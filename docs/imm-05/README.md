# IMM-05 — Tài liệu module

| Mục | Giá trị |
|---|---|
| Module | **IMM-05 — Hồ sơ thiết bị (Asset Documents)** |
| Wave | 1 |
| Trạng thái | Mature |
| Số file hiện có | 8 |
| Cập nhật cuối | 2026-07-27 (AC-CR-81 — mỗi dòng hồ sơ phơi TỆP THẬT) |
| Khối kiến trúc | B. KHỐI 2 |
| Đợt triển khai | 1 |
| Owner | PTP Khối 2 · Tổ HC-QLCL |

> File index của module IMM-05. Map cũ ↔ template chuẩn theo `docs/template/` (v4.1+).
> **Strategy: light-touch** — file 6-doc cũ giữ nguyên làm reference; bổ sung file mới theo template khi cần (xem `docs/template/MIGRATION_GUIDE.md`).

## Map cũ → Template chuẩn

| Template (chuẩn mới) | File hiện có | Trạng thái |
|---|---|---|
| 02 Analysis_Design | [`02_Analysis_Design.md`](./02_Analysis_Design.md) + `IMM-05_Module_Overview.md` + `IMM-05_Functional_Specs.md` | ✅ Có (file mới chuẩn template) |
| 03 Diagrams (ERD/Class/Sequence/Communication/Package) | [`03_Diagrams.md`](./03_Diagrams.md) + `IMM-05_Technical_Design.md` § Diagrams | ✅ Có (file mới chuẩn template) |
| 04 Backend_Design | [`04_Backend_Design.md`](./04_Backend_Design.md) + `IMM-05_Technical_Design.md` | ✅ Có (file mới chuẩn template) |
| 05 API_Specification | [`05_API_Specification.md`](./05_API_Specification.md) + `IMM-05_API_Interface.md` | ✅ Có (envelope chuẩn `{success, data}`) |
| 06 Frontend_Design | [`06_Frontend_Design.md`](./06_Frontend_Design.md) + `IMM-05_UI_UX_Guide.md` | ✅ Có (file mới chuẩn template) |
| 07 §I Test Plan + §III Security + §IV Code quality | `07_Testing_QA.md` | ✅ Có |
| 07 §II UAT Script | `IMM-05_UAT_Script.md` | ✅ Có |
| 08 Deployment + QMS Mapping | `08_Deployment.md` | ✅ Có |
| 09 User Guide + Release Notes + Traceability | `09_Release.md` | ✅ Có |

## Files hiện có

### Files chuẩn template mới (v4.1+)
- [`02_Analysis_Design.md`](./02_Analysis_Design.md) — Phân tích nghiệp vụ + Use Case + Functional Specs + NFR
- [`03_Diagrams.md`](./03_Diagrams.md) — ERD + Class Diagram + Sequence Diagram + Package Diagram
- [`04_Backend_Design.md`](./04_Backend_Design.md) — DocType + Workflow + Service + API + Scheduler
- [`05_API_Specification.md`](./05_API_Specification.md) — API Catalog + 16 endpoints + Envelope chuẩn
- [`06_Frontend_Design.md`](./06_Frontend_Design.md) — Sitemap + Mockup + Components + Pinia + UX rules

### Files tham chiếu (giữ trong module)
- [`07_Testing_QA.md`](./07_Testing_QA.md) — Test plan + UAT script + Security review
- [`08_Deployment.md`](./08_Deployment.md) — Deployment plan + QMS compliance mapping
- [`09_Release.md`](./09_Release.md) — User guide (VI) + Release notes + Traceability matrix

### Source docs (cũ) đã archive
Source docs (cũ) đã archive tại `docs/architecture/archive/imm-05/`:
- `IMM-05_API_Interface.md`
- `IMM-05_Functional_Specs.md`
- `IMM-05_Module_Overview.md`
- `IMM-05_Technical_Design.md`
- `IMM-05_UAT_Script.md`
- `IMM-05_UI_UX_Guide.md`

## Roadmap chuẩn hóa

- [x] Tạo **`02_Analysis_Design.md`** — theo template chuẩn v4.1+
- [x] Tạo **`03_Diagrams.md`** — ERD, Class, Sequence, Communication, Package diagrams
- [x] Tạo **`04_Backend_Design.md`** — Backend design chuẩn 3-tier
- [x] Tạo **`05_API_Specification.md`** — API Catalog với envelope `{success, data}` chuẩn AssetCore
- [x] Tạo **`06_Frontend_Design.md`** — Frontend design chuẩn Vue 3 + Pinia
- [x] Bổ sung **`07_Testing_QA.md`** — Test plan (unit/integration/coverage) + Security review + Code quality
- [x] Bổ sung **`08_Deployment.md`** — Deployment plan + QMS Mapping (NĐ98/WHO HTM) + Cấu hình môi trường thực nghiệm
- [x] Bổ sung **`09_Release.md`** — User guide tiếng Việt + Release notes + Traceability matrix
- [ ] **CR-75 (spec đã chốt 2026-07-25, chờ BE/FE):** `get_asset_documents` — `completeness_pct` tính thật, `document_status` xét hiệu lực (enum SSoT 5 giá trị) + `is_compliant`/`expired_required`/`is_expired`; curate op `getAssetDocuments` vào OAS mobile. Spec: [02 §IV.2 BR-05-17..21 + §IV.2.a ADR](./02_Analysis_Design.md) · [04 §4.3–§4.4](./04_Backend_Design.md) · [05 §2.7–§2.7.b](./05_API_Specification.md) · [06 §4.4](./06_Frontend_Design.md) · [07 §III.2.a](./07_Testing_QA.md)
- [ ] **CR-75b (backlog):** `applies_when_radiation` vào mẫu số áp dụng (nguồn `AC Asset Category.has_radiation`)
- [ ] **AC-CR-81 (spec đã chốt 2026-07-27, chờ BE/FE):** mỗi dòng `documents[]` của `get_asset_documents` phơi TỆP THẬT — 5 khoá `file_url`/`file_name`/`file_size`/`is_private`/`has_file` batch-resolve **1 query** từ DocType `File`; link mồ côi ⇒ `has_file=0` ∧ `file_url=""` (KHÔNG phát link chết); FE render «Mở tệp» / «Chưa đính kèm tệp». Spec: [02 §IV.2 BR-05-22..25 + §IV.2.b ADR-IMM05-04..07](./02_Analysis_Design.md) · [04 §4.4-bis](./04_Backend_Design.md) · [05 §2.7.c–§2.7.d](./05_API_Specification.md) · [06 §4.4-bis](./06_Frontend_Design.md) · [07 §III.2.b](./07_Testing_QA.md)
- [x] **CR-61(b) — phần METADATA:** đóng bởi AC-CR-81 (5 khoá tệp). *Phần còn mở (họ G6):* endpoint stream/proxy tệp riêng tư, URL ký hạn, tải offline
- [ ] Refactor `services/imm05.py` — tách `archive_old_versions`, `update_asset_completeness`, `_compute_document_status` ra service layer (Sprint 7)
- [ ] Thêm DB UNIQUE constraint cho `(asset_ref, doc_type_detail, doc_number)` (Sprint 7)
- [ ] Realtime push qua Socket.IO cho dashboard live update (Sprint 8)

## Tham chiếu

- Template chuẩn: [`../template/`](../template/)
- Migration guide: [`../template/MIGRATION_GUIDE.md`](../template/MIGRATION_GUIDE.md)
- Codebase ground truth (BE): `assetcore/services/imm05.py` (685 LOC, 2026-07-25) · `assetcore/api/imm05.py` (**16** `@frappe.whitelist()` endpoints)
- Codebase ground truth (FE): `frontend/src/types/imm05.ts` · `frontend/src/api/imm05.ts`

---

*Module index — auto-generated khi migration. Khi update file thực tế, manual sync README này.*

## Bổ sung P1 — Epic E1, phần NT-05 (14/12/2026)

Spec phân loại TTBYT A/B/C/D theo NĐ98 Đ4–Đ7, viết theo tài liệu COO 14/12/2026 §2 và `PLAN_trien_khai_16_yeu_cau_P1.md` (Đợt 1). Trạng thái: **spec, chưa code**.

| File | Mục |
|---|---|
| [02 Analysis & Design](./02_Analysis_Design.md) | Phần P1-E1: BR-05-26…34, ADR-IMM05-08/09 (Accepted), gap G-E1-01…12, 20, OQ-E1-01…04, 07, 08 đã chốt 15/12/2026 |
| [04 Backend](./04_Backend_Design.md) | §P1-E1: trường DocType, controller/service, patch |
| [05 API](./05_API_Specification.md) | §P1-E1: endpoint sửa + `get_device_class_register` |
| [06 Frontend](./06_Frontend_Design.md) | §P1-E1: màn hình chạm tới, nhãn A–D, guard |
| [07 Testing](./07_Testing_QA.md) | Phần P1-E1: 6 tiêu chí nghiệm thu E1 nguyên văn, TC-IMM05-E1-01…15 |

Phần điểm EM (NT-12) của cùng epic: [`../imm-08/README.md`](../imm-08/README.md).

## Bổ sung P1 — Epic E3 Kiểm kê định kỳ thiết bị + BC-15 (15/12/2026)

Spec kiểm kê, hồ sơ thiếu mất và báo cáo kê khai tài sản công theo tài liệu COO 14/12/2026 §4, §6.1/§6.7/§6.8, §11.3 và `PLAN_trien_khai_16_yeu_cau_P1.md` (Đợt 5). Trạng thái: **spec chốt, code đang viết** (nhánh `feat/p1-e3-stocktake`): 02 Phần P1-E3 (BR-05-E3-01…25, BR-05-BC15-01…08, ADR-IMM05-10…13, OQ-E3-01…14 đã chốt) · 03 Phần P1-E3 · 04 §P1-E3 (9 DocType, 2 workflow, MSG `IMM05-STK/ALC/BC15-*`) · 05 §P1-E3 (21 endpoint S/L/R) · 06 §P1-E3 (7 route) · 07 Phần P1-E3 (AC nguyên văn COO, TC-IMM05-E3-01…42, TC-IMM05-BC15-01…08) · 08 §P1-E3.
