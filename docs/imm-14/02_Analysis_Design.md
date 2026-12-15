# 02 — Phân tích thiết kế nghiệp vụ (IMM-14 Giải nhiệm thiết bị)

| Mục | Giá trị |
|---|---|
| Module | IMM-14 — Giải nhiệm thiết bị |
| Phạm vi | Đóng vòng đời asset, đối soát kho – kế toán – hồ sơ, phát hành closure record |
| Owner | BA — Tổ HC-QLCL & Risk · System Analyst — CMMS/IMMIS |
| Liên kết | [03 Diagrams](./03_Diagrams.md) · [04 Backend](./04_Backend_Design.md) · [05 API](./05_API_Specification.md) · [06 Frontend](./06_Frontend_Design.md) |

> **Mục đích**: hợp đồng nghiệp vụ mô tả quy trình *đóng vĩnh viễn* vòng đời thiết bị y tế: từ khi nhận decision IMM-13 đến khi asset bị xoá khỏi inventory hoạt động và được lưu trữ kèm closure record để audit. Module phải bảo đảm 3 đối soát: **tài sản (asset registry) – kho (vật tư & phụ tùng) – kế toán (giá trị còn lại / thanh lý)**, kèm **hồ sơ pháp lý** (giấy phép, đăng ký lưu hành) đã được archive đúng quy định NĐ98/2021.

---

# Phần I — Module Overview

## I.0. Khảo sát hiện trạng (As-Is)

Tại đa số bệnh viện công VN, thanh lý / giải nhiệm thiết bị y tế đang chạy bằng giấy + Excel rời rạc:

- Quyết định thanh lý phát hành dạng giấy, ký tay, scan rồi lưu rời ở Phòng Vật tư – TBYT.
- Hồ sơ pháp lý (giấy phép, đăng ký lưu hành, hồ sơ định danh) lưu trong tủ; khi giải nhiệm thường KHÔNG có thao tác archive chính thức → khi audit không tìm được.
- Đối soát giữa **sổ tài sản** (Phòng TCKT), **kho phụ tùng** (Kho), và **registry kỹ thuật** (Tổ TBYT) thường lệch — phụ tùng còn tồn trong kho cho asset đã thanh lý vẫn chiếm chỗ.
- Dữ liệu bệnh nhân (PII / PHI) trên thiết bị (vd siêu âm, monitor, máy thở) thường KHÔNG có quy trình sanitization được kiểm soát.
- Báo cáo tổng kết end-of-life chậm — không có dashboard số lượng / chi phí / lý do giải nhiệm theo năm.

WHO Decommissioning §3.8 (Inventory system & decommissioning report, line 1313–1337) mô tả chính nỗi đau này: cần *one decommissioning document* để admin gỡ asset khỏi registry — phần lớn cơ sở chưa làm chuẩn.

## I.1. Pitch

IMM-14 đóng vòng đời thiết bị y tế bằng một **closure record** duy nhất, ràng buộc đối soát 3 chiều (tài sản – kho – kế toán) và bắt buộc archive hồ sơ pháp lý + sanitization dữ liệu trước khi xoá khỏi registry hoạt động. Người dùng bấm "Đóng vòng đời" → hệ thống tự kiểm tra điều kiện đóng (không còn WO mở, không còn calibration sắp tới, đã có Decommission Decision của IMM-13), cho phép nhập kết quả sanitization, gắn biên bản, đối soát phụ tùng tồn, ghi giá trị thanh lý / điều chuyển — kết thúc bằng asset chuyển trạng thái `decommissioned` không thể đảo ngược (trừ rollback có duyệt).

Giá trị đo được: tỉ lệ asset có closure record đầy đủ đạt 100% sau go-live, thời gian đóng giảm từ trung bình *~4 tuần* (thủ công) xuống *≤5 ngày làm việc*, 0% lệch sổ tài sản – kho khi audit cuối năm.

## I.2. Vị trí trong WHO HTM lifecycle

Module nằm tại **giai đoạn cuối** của lifecycle:

- ⬜ Needs · ⬜ Procurement · ⬜ Install · ⬜ Operation · ⬜ Maintenance · ✅ **Decommission**

WHO HTM xếp Decommission là pha cuối (Decommissioning Medical Devices, §3.1, line 990–1016). IMM-14 nhận input từ IMM-13 (quyết định ngừng sử dụng) và là *điểm thoát duy nhất* khỏi registry hoạt động — không có module nào khác được phép xoá asset.

## I.3. Stakeholders & Actors

| Vai trò | Người dùng thực | Quan tâm chính | Tần suất | Loại |
|---|---|---|---|---|
| Trưởng phòng P.VT,TBYT | 1 người / cơ sở | Phê duyệt closure cuối, ký quyết định thanh lý | Theo lô (hàng quý) | Approver |
| PTP Khối 2 | 1–2 người | Điều phối closure, đối soát kỹ thuật | Hàng tuần | Primary |
| Nhóm HTM / Workshop | 3–5 người | Thực thi sanitization, gỡ thiết bị, gắn biên bản | Hàng tuần | Primary |
| Tổ HC-QLCL & Risk | 2 người | Audit closure record, kiểm tra archive hồ sơ | Hàng tháng | Auditor |
| Phòng KH-TC / TCKT | 2 người | Đối soát giá trị tài sản, ghi thanh lý kế toán | Theo lô | Approver (mảng tài chính) |
| Kho trung tâm | 1–2 người | Đối soát phụ tùng tồn, nhập kho lại / huỷ | Hàng tuần | Primary (mảng kho) |
| CNTT / DPO | 1 người | Xác nhận sanitization PII/PHI | Theo asset có dữ liệu | Approver (data) |
| Ban kiểm toán nội bộ | 1 người | Đọc closure record cuối năm | Hàng năm | Auditor |

(Bắt buộc ≥1 Primary + 1 Auditor ✅)

## I.4. Scope

**In-scope**:

- Tiếp nhận asset đã có Decommission Decision từ IMM-13 (`asset_status = pending_decommission`).
- Đối soát 3 chiều: registry kỹ thuật ↔ kho phụ tùng ↔ sổ tài sản kế toán.
- Archive hồ sơ pháp lý (giấy phép, đăng ký lưu hành, hồ sơ định danh) — chuyển từ active sang archived.
- Sanitization dữ liệu (PII/PHI) — checklist + xác nhận của CNTT/DPO.
- Phát hành **Asset Closure Record** = chứng từ duy nhất đóng vòng đời.
- Cập nhật `asset_status = decommissioned` (final state) và lifecycle event `decommissioned`.
- Dashboard tổng kết end-of-life theo năm / lý do / phương thức xử lý cuối (disposal/donation/sale/trade-in).

**Out-of-scope**:

- Quyết định *có nên ngừng sử dụng hay không* — thuộc IMM-13.
- Quy trình thầu thanh lý / đấu giá — chỉ ghi nhận kết quả, không tổ chức thầu.
- Vật lý xử lý chất thải nguy hại → tham chiếu SOP xử lý chất thải y tế (ngoài phạm vi IMMIS).

**Assumptions**:

- IMM-13 đã hoàn tất và chuyển asset về `pending_decommission` trước khi IMM-14 được gọi.
- Kế toán dùng cùng mã asset_no với CMMS (giả định khớp; nếu lệch, xử lý ngoài hệ thống).

**Dependencies**:

- DocType: `AC Asset` (registry — IMM-04), `IMM Decommission Decision` (IMM-13), `IMM Asset Closure` (mới — IMM-14), `IMM Spare Part Stock` (IMM-15), `IMM Document` (IMM-05).
- Module ràng buộc: IMM-13 (input), IMM-15 (đối soát kho), IMM-05 (archive hồ sơ), IMM-08/09/11 (close work order còn mở).

## I.5. KPI mục tiêu

| KPI | Định nghĩa | Baseline | Target | Đo ở đâu |
|---|---|---|---|---|
| % asset có closure record đầy đủ | Asset trạng thái `decommissioned` có đủ 7 mục bắt buộc (decision, sanitization, đối soát kho, đối soát kế toán, archive hồ sơ, biên bản, giá trị cuối) / tổng asset đã giải nhiệm | *(Cần khảo sát baseline)* | 100% | `IMM Asset Closure` join `AC Asset` |
| Thời gian đóng trung bình | Ngày từ `pending_decommission` đến `decommissioned` | *(Cần khảo sát baseline)* | ≤5 ngày làm việc | Lifecycle event diff |
| % lệch sổ tài sản – kho cuối năm | Số asset đã giải nhiệm còn vướng phụ tùng tồn / tổng | *(Cần khảo sát baseline)* | 0% | Reconciliation report |
| % closure rollback | Closure phải mở lại sau khi `decommissioned` / tổng | *(Cần khảo sát baseline)* | <2% | Audit log |
| Tỉ lệ archive hồ sơ pháp lý đúng | Asset đã giải nhiệm có hồ sơ IMM-05 chuyển archived / tổng | *(Cần khảo sát baseline)* | 100% | IMM-05 status report |

WHO HTM (§3.8, line 1322–1337) đề xuất closure report bao gồm: date, type, location, condition, reasons, process, end status, cost, value, personnel — bộ KPI trên cover các trục này.

## I.6. Ràng buộc Compliance

| Quy định | Yêu cầu áp lên module | Doc tham chiếu |
|---|---|---|
| NĐ98/2021/NĐ-CP | Thanh lý / huỷ thiết bị y tế phải có biên bản, hồ sơ chứng minh; thiết bị có chứa nguồn phóng xạ / nguy cơ sinh học cần quy trình riêng | NĐ98/2021 §quy định thanh lý |
| QĐ 3107/QĐ-BYT (mã GMDN) | Mã GMDN giữ trong closure record để truy nguyên loại thiết bị về sau | `../gmdn/Quyết định 3107_QĐ-BYT.md` |
| QĐ 69/QĐ-BYT (phân loại A/B/C/D) | Asset loại C, D bắt buộc thêm bước đánh giá rủi ro WHO §3.2 | `../gmdn/Quyết định 69_QĐ-BYT.md` |
| WHO HTM Decommissioning | §3.1 quy trình 5 bước; §3.2 risk & cost; §3.6 data sanitization; §3.8 closure report | `../WHO/WHO - Decommissioning medical devices.md` |
| ISO 13485 (8.5) | Improvement / corrective — closure record là evidence cho non-conformance loop | ISO 13485:2016 |
| Luật bảo vệ dữ liệu y tế (NĐ13/2023, NĐ47/2024) | Sanitization PII/PHI bắt buộc cho thiết bị có lưu trữ dữ liệu bệnh nhân | NĐ13/2023, NĐ47/2024 |
| QC-IMMIS-04 (nội bộ) | Chính sách ngừng sử dụng – điều chuyển – giải nhiệm – đóng vòng đời | Architecture line 414 |

## I.7. Risk & Open questions

**Risk**

| Risk | Likelihood | Impact | Giảm thiểu |
|---|---|---|---|
| Sanitization PII/PHI bị bỏ qua → rò rỉ dữ liệu bệnh nhân | Trung bình | Cao (pháp lý + uy tín) | Bắt buộc gate CNTT/DPO ký xác nhận trước khi closure |
| Đối soát kho lệch — phụ tùng đã giải nhiệm vẫn còn trong kho | Cao | Trung bình | Cron tuần đối chiếu IMM-15 stock theo asset đã `decommissioned` |
| Closure rollback sai làm asset "sống lại" mâu thuẫn kế toán | Thấp | Cao | Workflow rollback phải có 2 chữ ký (Trưởng phòng + KH-TC) |
| Hồ sơ pháp lý chưa archive đã xoá registry | Trung bình | Cao (audit fail) | Validator chặn `decommissioned` nếu IMM-05 docs chưa `archived` |
| Thiếu closure record cho asset đã thanh lý trước go-live (legacy) | Cao | Trung bình | Có module migration tạo closure record dạng `legacy_imported` |

**Open questions**

| Open question | Owner | Deadline |
|---|---|---|
| Mã closure record có cần giữ format thống nhất với mã thanh lý kế toán? | KH-TC + CMMS | Sprint W3-1 |
| Sanitization cho thiết bị nhỏ không có ổ cứng — có cần checklist riêng? | CNTT + Workshop | Sprint W3-1 |
| Thiết bị donation / điều chuyển sang cơ sở khác — closure hay chỉ archive? | Trưởng phòng | Trước Đợt 3 kick-off |
| Có cần API trả closure record về HIS để cập nhật dashboard điều hành? | CMMS + CNTT | Sprint W3-2 |

## I.8. Roadmap thực thi

| Sprint | Hạng mục | Owner | Status |
|---|---|---|---|
| W3-1 | DocType + Workflow `IMM Asset Closure` (skeleton) | BE Team | Planned |
| W3-1 | Service `imm14.create_closure`, `imm14.reconcile`, `imm14.finalize` (3-tier) | BE Team | Planned |
| W3-2 | Tích hợp gate IMM-13 → IMM-14 (asset_status precondition) | BE Team | Planned |
| W3-2 | FE list + form closure (Vue 3 + Pinia) | FE Team | Planned |
| W3-3 | Dashboard end-of-life (số lượng / lý do / chi phí) | FE Team + BI | Planned |
| W3-3 | Cron đối soát kho IMM-15 ↔ asset đã decommissioned | BE Team | Planned |
| W3-4 | UAT + migration legacy asset | BA + QA | Planned |
| W3-4 | Go-live + handover QC-IMMIS-04 evidence pack | QLCL | Planned |

---

# Phần II — Quy trình nghiệp vụ (BPMN)

## II.1. Phân biệt 3 khái niệm

- **Business Process** = tổ chức làm thế nào (file này, phần II)
- **Use Case** = actor + system + goal (Phần III)
- **Workflow** = DocType state + transition (file [04 §III](./04_Backend_Design.md))

## II.2. As-Is process (chưa có hệ thống)

Bệnh viện hiện tại: Phòng VT-TBYT đề xuất thanh lý → Trưởng phòng ký giấy → KH-TC ghi sổ → Kho thông báo phụ tùng → thiết bị bị tháo dỡ → KHÔNG có một hồ sơ thống nhất, đối soát rời rạc.

```mermaid
flowchart TD
    A[Tổ TBYT đề xuất thanh lý] --> B[Trình giấy lên TPP]
    B --> C[TPP ký quyết định giấy]
    C --> D[Scan & lưu cabinet]
    D --> E[KH-TC ghi sổ tài sản]
    D --> F[Kho gỡ phụ tùng riêng]
    D --> G[Workshop tháo thiết bị]
    E --> X[Báo cáo cuối năm — đối soát thủ công]
    F --> X
    G --> X
    X --> Y[Lệch số liệu, mất hồ sơ]
```

## II.3. Pain points

| # | Pain | Tác động |
|---|---|---|
| 1 | Không có 1 hồ sơ closure thống nhất, mỗi phòng giữ 1 bản | Audit fail, mất evidence |
| 2 | Phụ tùng tồn kho không gỡ kịp khi asset thanh lý | Chiếm chỗ, sai số tồn kho |
| 3 | Sanitization dữ liệu bệnh nhân không có quy trình | Rủi ro rò rỉ PII/PHI, vi phạm NĐ13/2023 |
| 4 | Hồ sơ pháp lý không archive — khi audit không truy được | Vi phạm NĐ98/2021 |
| 5 | Báo cáo end-of-life làm thủ công cuối năm, mất 2–3 tuần | Chậm quyết định tái đầu tư |

## II.4. To-Be process (với AssetCore IMM-14)

```mermaid
flowchart TD
    subgraph IMM13["IMM-13"]
        T0[Decommission Decision approved] --> T1[asset_status = pending_decommission]
    end
    subgraph KTV["Workshop / HTM"]
        T1 --> A1[Tạo IMM Asset Closure draft]
        A1 --> A2[Liệt kê WO mở · Calib · PM]
        A2 --> A3[Đóng / chuyển WO còn mở]
    end
    subgraph CNTT["CNTT / DPO"]
        A3 --> B1[Sanitization checklist]
        B1 --> B2{PII/PHI cleared?}
        B2 -->|Không| B3[Loop lại sanitization]
        B2 -->|Có| B4[Ký xác nhận DPO]
    end
    subgraph Kho["Kho trung tâm"]
        B4 --> C1[Đối soát phụ tùng IMM-15]
        C1 --> C2[Nhập kho lại / huỷ phụ tùng]
    end
    subgraph KHTC["KH-TC / TCKT"]
        C2 --> D1[Đối soát sổ tài sản]
        D1 --> D2[Ghi giá trị thanh lý / điều chuyển]
    end
    subgraph QLCL["Tổ HC-QLCL"]
        D2 --> E1[Archive hồ sơ IMM-05]
        E1 --> E2[Sinh closure report]
    end
    subgraph TPP["Trưởng phòng"]
        E2 --> F1[Phê duyệt closure cuối]
        F1 --> F2[asset_status = decommissioned]
        F2 --> F3[Lifecycle event 'decommissioned']
    end
    subgraph System["AssetCore"]
        F3 --> Z1[Cron đối soát hàng tuần]
        F3 --> Z2[Dashboard end-of-life]
    end
```

## II.5. So sánh As-Is vs To-Be

| Tiêu chí | As-Is | To-Be |
|---|---|---|
| Hồ sơ trung tâm | Không | `IMM Asset Closure` duy nhất |
| Đối soát kho | Thủ công cuối năm | Online, gate trước closure |
| Sanitization PII/PHI | Không quy trình | Checklist bắt buộc + ký DPO |
| Archive hồ sơ pháp lý | Không liên kết | Auto chuyển IMM-05 → archived |
| Báo cáo end-of-life | Excel cuối năm | Dashboard real-time |

---

# Phần III — Use Case

## III.1. Actor

- **HTM Engineer** (Workshop / HTM): tạo và driver closure.
- **DPO / IT** (CNTT): ký sanitization.
- **Storekeeper** (Kho): đối soát phụ tùng.
- **Accountant** (KH-TC): đối soát giá trị tài sản.
- **QLCL Officer**: archive hồ sơ + audit closure.
- **Department Head** (Trưởng phòng VT-TBYT): phê duyệt cuối.
- **System / Cron**: đối soát định kỳ, sinh dashboard.

## III.2. Use Case list

| UC ID | Tên | Actor chính | Mô tả ngắn |
|---|---|---|---|
| UC-14-01 | Tạo closure record từ IMM-13 decision | HTM Engineer | Khởi tạo `IMM Asset Closure` cho asset `pending_decommission` |
| UC-14-02 | Đóng work order còn mở | HTM Engineer | Force close / transfer WO PM/CM/Calib trước closure |
| UC-14-03 | Sanitization PII/PHI | DPO | Check checklist sanitization, ký xác nhận |
| UC-14-04 | Đối soát phụ tùng kho | Storekeeper | Đối chiếu IMM-15 stock theo asset, nhập lại / huỷ |
| UC-14-05 | Đối soát giá trị tài sản | Accountant | Đối chiếu sổ tài sản, ghi giá trị thanh lý / điều chuyển |
| UC-14-06 | Archive hồ sơ pháp lý | QLCL Officer | Chuyển IMM-05 docs sang `archived`, gắn vào closure |
| UC-14-07 | Phê duyệt closure cuối | Department Head | Approve closure → asset chuyển `decommissioned` |
| UC-14-08 | Rollback closure | Department Head + Accountant | Mở lại closure trong vòng N ngày, đảo asset_status |
| UC-14-09 | Dashboard end-of-life | All | Xem KPI, lý do, chi phí giải nhiệm theo kỳ |
| UC-14-10 | Migration legacy closure | System | Import closure cho asset thanh lý trước go-live |

## III.3. UC chi tiết — UC-14-07 Phê duyệt closure cuối

- **Actor**: Department Head
- **Precondition**: Closure ở state `Pending Approval`. Sanitization đã ký, đối soát kho/kế toán xong, hồ sơ archive xong.
- **Trigger**: User mở closure và bấm "Phê duyệt".
- **Main flow**:
  1. System validate đầy đủ 7 mục bắt buộc (xem Phần IV business rule BR-14-01).
  2. System hiển thị summary: asset, lý do, phương thức xử lý cuối, giá trị, người ký.
  3. User xác nhận → workflow chuyển `Pending Approval → Closed`.
  4. System cập nhật `asset.asset_status = decommissioned`, sinh `Asset Lifecycle Event` type `decommissioned`.
  5. System đánh dấu `IMM Document` của asset thành `archived`.
  6. System emit hook `imm14_asset_closed` → IMM-15 cron, IMM-16 audit, dashboard.
- **Alt flow A1**: Nếu validate fail → block, hiển thị danh sách mục thiếu.
- **Alt flow A2**: Nếu user là người tạo closure → block (separation of duties).
- **Postcondition**: Asset không còn xuất hiện trong list active; xuất hiện trong list `decommissioned` chỉ-đọc.

## III.4. UC chi tiết — UC-14-08 Rollback closure

- **Actor**: Department Head + Accountant (cần 2 chữ ký).
- **Precondition**: Closure ở state `Closed`. Trong vòng `rollback_window_days` (config — gợi ý 30 ngày).
- **Trigger**: User mở closure và bấm "Yêu cầu rollback" + nhập lý do.
- **Main flow**:
  1. Workflow `Closed → Rollback Requested`. Notify Accountant.
  2. Accountant xác nhận → `Rollback Requested → Reopened`.
  3. Asset trở lại `pending_decommission`. Lifecycle event `closure_rolled_back`.
  4. Hồ sơ IMM-05 unarchive về trạng thái trước.
- **Alt flow**: Quá `rollback_window_days` → block, yêu cầu mở change request thủ công.
- **Postcondition**: Closure record giữ lại lịch sử rollback (audit trail).

---

# Phần IV — Functional specs

## IV.1. User stories

- **US-14-01**: Là HTM Engineer, tôi muốn tạo closure record từ asset đã có Decommission Decision để bắt đầu quy trình đóng vòng đời.
- **US-14-02**: Là DPO, tôi muốn xác nhận sanitization dữ liệu trước khi closure được duyệt để đảm bảo tuân thủ NĐ13/2023.
- **US-14-03**: Là Storekeeper, tôi muốn thấy danh sách phụ tùng tồn của asset để xử lý nhập lại hoặc huỷ.
- **US-14-04**: Là Accountant, tôi muốn ghi giá trị thanh lý / điều chuyển vào closure để khớp sổ tài sản.
- **US-14-05**: Là Department Head, tôi muốn duyệt closure cuối và biết hệ thống sẽ tự cập nhật status asset + archive hồ sơ.
- **US-14-06**: Là QLCL, tôi muốn xuất closure record cho audit cuối năm.
- **US-14-07**: Là Manager, tôi muốn dashboard end-of-life để biết lý do giải nhiệm và chi phí.

## IV.2. Acceptance Criteria (sample US-14-05)

- AC1: Khi closure ở `Pending Approval` và Department Head bấm Approve, system **phải** chạy validator BR-14-01 trước.
- AC2: Nếu thiếu bất kỳ trong 7 mục bắt buộc → reject, hiển thị thông báo cụ thể mục thiếu.
- AC3: Sau Approve, asset_status `pending_decommission → decommissioned` **trong cùng transaction**.
- AC4: Sau Approve, sinh đúng 1 `Asset Lifecycle Event` type `decommissioned`.
- AC5: Sau Approve, IMM-05 docs có `linked_asset = asset` chuyển `archived`; nếu fail, rollback toàn bộ transaction.
- AC6: Người tạo closure **không được** là người approve (separation of duties — block ở UI và BE).

## IV.3. Business rules

- **BR-14-01 (7 mục bắt buộc trước Approve)**: closure phải có (1) link Decommission Decision IMM-13, (2) sanitization signed, (3) reconciliation kho `done`, (4) reconciliation kế toán `done`, (5) hồ sơ IMM-05 ready-to-archive, (6) đã đóng/transfer mọi WO mở của asset, (7) phương thức xử lý cuối (disposal/donation/sale/trade-in/internal_reassignment).
- **BR-14-02 (Separation of duties)**: `created_by` ≠ `approved_by`.
- **BR-14-03 (Single closure per asset)**: chỉ 1 closure active per asset; tạo closure thứ 2 → reject.
- **BR-14-04 (Rollback window)**: rollback chỉ được phép trong `rollback_window_days` (mặc định 30); ngoài window → block, yêu cầu change control.
- **BR-14-05 (Sanitization gate)**: nếu `asset.has_patient_data = true` → DPO sign bắt buộc; nếu false → checklist optional nhưng vẫn ghi log.
- **BR-14-06 (Asset state lock)**: asset đã `decommissioned` không cho phép sửa từ bất kỳ module khác (gate ở `AC Asset.before_save`).
- **BR-14-07 (Hồ sơ pháp lý)**: nếu IMM-05 còn docs `active` cho asset, closure phải set chúng `archived` cùng transaction.
- **BR-14-08 (Phụ tùng tồn)**: nếu IMM-15 stock cho asset > 0, phải có quyết định "tái sử dụng / huỷ" cho từng dòng — không cho closure approve nếu còn dòng `pending`.

---

# Phần V — Non-functional requirements (NFR)

| Nhóm | Yêu cầu | Mức |
|---|---|---|
| Performance | Tạo closure draft P95 | <500 ms |
| Performance | Approve closure (validate + cập nhật asset + lifecycle event + archive docs) P95 | <2000 ms |
| Performance | Dashboard end-of-life load | <3 s với 5 năm dữ liệu |
| Security | Approve closure | RBAC role `IMM-14 Approver` (Trưởng phòng) only |
| Security | Sanitization sign | RBAC role `DPO` only |
| Security | Rollback | RBAC role `Trưởng phòng` + `KH-TC` (2-of-2) |
| Audit | Mọi state transition + giá trị tiền | log đầy đủ vào `IMM Audit Trail` |
| Reliability | Approve closure phải atomic — nếu archive IMM-05 fail → rollback toàn bộ | Yêu cầu transaction |
| Usability | Form closure cho HTM Engineer | Hoàn tất ≤10 phút |
| Compliance | Closure record xuất PDF | Dùng được làm evidence audit NĐ98 |
| Data | Sau `decommissioned`, asset chuyển vào view-only | Bắt buộc |
| Data | Closure record giữ ≥10 năm | Theo NĐ98 + ISO 13485 |

---

---

# Phần VI — Wave 2 MVP: Cổng "Hồ sơ giải nhiệm" (Decommission Closure Gate)

> **Self-Correction (2026-06-04).** Phần I–V mô tả IMM-14 *đầy đủ* (reconciliation 3-chiều, archive IMM-05, rollback, dashboard) = mục tiêu Đợt 3. **Vòng 2 chỉ làm một lát cắt hẹp** = closure-record + gate + audit + entrypoint FE. Phần VI là hợp đồng CHỐT cho vòng 2; các phần khác giữ làm `[ROADMAP]`.

## VI.1. Đề mục & 5 câu hỏi domain

- **WHO HTM stage:** Giai đoạn 6 — Decommission. WHO §3.6 (data sanitization), §3.8 (decommissioning report / inventory removal).
- **NĐ98 article:** thanh lý/huỷ thiết bị y tế cần hồ sơ chứng minh + biên bản; phân loại C/D (High/Critical) ràng buộc thêm xử lý dữ liệu (NĐ13/2023 PII/PHI).
- **Stakeholder owns step:** Trưởng phòng VT-TBYT (Department Head) ký duyệt closure; HTM Engineer khởi tạo.
- **Lifecycle event produced:** `decommissioned` (qua `transition_asset_status`).
- **Hậu quả nếu data sai:** asset bị xoá khỏi vận hành mà không có evidence sanitization → rò rỉ PII/PHI + audit fail NĐ98; hoặc asset đang dở phiếu bảo trì bị thanh lý → WO mồ côi (NEG-09 chặn).

## VI.2. Scope-fence vòng 2

**In:** DocType `Asset Decommission` (submittable) · gate chặn `lifecycle_status=Decommissioned` nếu chưa có closure approved trỏ đúng asset · side-effect khi Approve (transition + lifecycle event + audit + cancel pending depreciation, **reuse cơ chế có sẵn**) · idempotent + terminal · entrypoint FE thật trên màn asset detail (IMM-00).

**Out:** IMM-13 stand-down/reassignment/replacement-review · đối soát kho IMM-15 / sổ kế toán · IMM-05 archive · rollback 2-step · donation/sale logistics · dashboard end-of-life · print format. (Tất cả = `[ROADMAP]` Đợt 3.)

## VI.3. GATE chính (đo được) — acceptance

1. **KHÔNG** asset nào sang `lifecycle_status='Decommissioned'` nếu chưa tồn tại 1 `Asset Decommission` docstatus=1 (Approved) trỏ đúng asset. Gọi `transition_asset_status(to=Decommissioned)` khi chưa có record hợp lệ → raise `InvalidAssetTransition`/`ServiceError(BAD_STATE)` (message VI), `lifecycle_status` GIỮ NGUYÊN.
2. Record bắt buộc đủ trường trước Approve: `disposal_method` ∈ {Huỷ, Điều chuyển/Donation, Bán/Trade-in, Lưu trữ} + `patient_data_sanitized`=true (BẮT BUỘC với risk High/Critical = NĐ98 C/D, WHO §3.6) + `decommission_reason` ≥ 20 ký tự + `responsible`. Thiếu → throw, không submit.
3. Approve thành công → tự (a) `transition_asset_status→Decommissioned` (qua state-machine guard + NEG-09 GIỮ NGUYÊN), (b) đúng 1 `Asset Lifecycle Event` `decommissioned` `root_record`=tên closure, (c) 1 `IMM Audit Trail` `State Change` với `change_summary` chứa `disposal_method` + `patient_data_sanitized`. Pending depreciation → Cancelled (reuse `_cancel_pending_depreciation`).
4. Idempotent + terminal: asset đã Decommissioned → tạo/Approve closure thứ 2 bị chặn. Approve 2 lần cùng record → no double event, no double cancel depreciation.
5. FE: nút "Giải nhiệm thiết bị" trên màn asset detail mở modal → gọi API mới; nhãn VI 100%; lỗi gate → toast cảnh báo (không "Lỗi hệ thống").

## VI.4. Business rules vòng 2 (chi tiết → `04 §IX.4`)

BR-14-W2-01 (GATE) · -02 (disposal_method) · -03 (sanitization gate risk C/D) · -04 (reason ≥ 20) · -05 (responsible) · -06 (terminal/idempotent) · -07 (single active per asset) · -08 (no double effect) + reuse NEG-09.

> **Lưu ý reuse (KHÔNG viết lại):** `transition_asset_status` (services/imm00.py:92) đã có state machine + NEG-09 + lifecycle event `decommissioned` + audit `State Change` + `_cancel_pending_depreciation`. Service IMM-14 vòng 2 CHỈ orchestrate (validate field + gọi transition với reason chứa disposal_method/patient_data_sanitized). Spec BE/FE/API CHỐT ở `04 §IX`, `05 §6`, `06 §11`.

---

# Phần VII — Wave 2 Vòng 2: Danh sách "Biên bản giải nhiệm" (Decommission register / tra cứu)

> **Delta so với bản trước (2026-07-02).** Phần VI đã CHỐT *write-path* (tạo + duyệt closure). Vòng 2 bổ sung **read/list surface** để tra cứu & báo cáo hồ sơ giải nhiệm — WHO §3.8 (decommissioning report / inventory removal register) yêu cầu danh mục thiết bị đã giải nhiệm truy vết được cho audit NĐ98. Trước vòng này module IMM-14 **vô hình** trên FE (sidebar `items: []`, không route riêng — chỉ vào được qua nút trên màn asset detail). Phần VII biến IMM-14 thành module tra-cứu-được.

## VII.1. Đề mục & 5 câu hỏi domain

- **WHO HTM stage:** Giai đoạn 6 — Decommission. **WHO §3.8** — "inventory system & decommissioning report": bệnh viện phải giữ **register** thiết bị đã giải nhiệm (ngày, phương thức xử lý, người chịu trách nhiệm) làm evidence.
- **NĐ98 article:** hồ sơ thanh lý/huỷ phải **lưu trữ + tra cứu được** (≥10 năm, xem NFR Phần V). Danh sách này là entrypoint tra cứu evidence.
- **Stakeholder owns step:** Tổ HC-QLCL & Risk + Auditor tra cứu/xuất báo cáo; Commissioning/Compliance Manager theo dõi. (Đọc = mọi vai có `decommission.read`.)
- **Lifecycle event produced:** KHÔNG — read-only, không sinh event/record (không mutate). Đây là surface *đọc* thuần.
- **Hậu quả nếu data sai:** rò hồ sơ ngoài quyền (list bỏ qua DocPerm) → lộ thông tin thanh lý tài sản/PII scope khác; hoặc count≠rows → báo cáo sai số lượng thiết bị đã giải nhiệm (audit NĐ98 fail). → RBAC + invariant count==rows là bắt buộc (VII.4).

## VII.2. Scope-fence (Boundaries)

**Always (In-scope vòng này):**
- 1 endpoint đọc: `assetcore.api.imm14.list_decommissions(filters, page, page_size)` — envelope `{data, pagination}` mirror `list_compliance_findings` (imm16).
- 1 route FE `/decommissions` + `DecommissionListView` (bảng, filter, empty-state, pagination, row-click → `/assets/:asset`).
- 1 mục sidebar IMM-14 "Biên bản giải nhiệm" (`items: []` → có 1 item) → module hết vô hình.
- Read đi qua **DocPerm** `Asset Decommission` (KHÔNG `ignore_permissions`) — xem ADR-IMM14-LIST-01.

**Never (Out — giữ `[ROADMAP]` Đợt 3):**
- KHÔNG trang chi tiết `/decommissions/:name` riêng (row-click điều hướng về **asset**, không mở closure detail — closure detail vẫn là ROADMAP; `get_decommission` đã có nhưng chưa gắn route).
- KHÔNG export/PDF, KHÔNG dashboard end-of-life, KHÔNG reconciliation/rollback (Phần I–V).
- KHÔNG thêm/sửa field DocType `Asset Decommission` (schema đã đủ — chỉ đọc).
- KHÔNG free-text search / or_filters ở vòng này (chỉ 3 filter equality: `workflow_state`, `disposal_method`, `asset`).

## VII.3. GATE chính (đo được) — acceptance

1. `GET list_decommissions` trả envelope `{data:[...], pagination:{page,page_size,total,total_pages,...}}`; mặc định `order_by="decommissioned_on desc, creation desc"` (fallback creation desc khi `decommissioned_on` NULL cho record Draft).
2. Mỗi row đủ 9 khoá: `name` (DECOM-YYYY-####), `asset`, `asset_name_snapshot`, `risk_classification_snapshot`, `workflow_state`, `disposal_method`, `decommissioned_on`, `responsible`, `responsible_name` (full name resolve từ User — **KHÔNG rò email**, mirror `get_decommission`, theo LL-FE-53 / user_source policy).
3. Filter đo được: `workflow_state` ∈ {Draft, Approved, Cancelled}, `disposal_method` ∈ {Huỷ, Điều chuyển/Donation, Bán/Trade-in, Lưu trữ}, `asset` — mỗi filter thu hẹp đúng tập; filters rỗng `{}` → toàn bộ theo scope quyền.
4. **RBAC (VII.4):** user thiếu `decommission.read` → `PermissionError` (cap-403) hoặc tập rỗng theo scope; KHÔNG rò hồ sơ ngoài quyền. **Invariant count==rows** giữ.
5. FE `/decommissions` render bảng nhãn VI 100% (cột + trạng thái + empty-state); row-click → `/assets/:asset`; sidebar có mục "Biên bản giải nhiệm" (cap `decommission.read`).

## VII.4. Business rules vòng 2 (read-path)

- **BR-14-W2-09 (RBAC-DocPerm):** endpoint gọi `rbac.require("decommission.read")` (cap → `("Asset Decommission","read")`, rbac.py:112) + list đi qua `frappe.get_list(..., ignore_permissions=False)`. KHÔNG dùng `BaseRepository.list` (nó gọi `frappe.get_all` = bỏ qua DocPerm). Xem ADR-IMM14-LIST-01.
- **BR-14-W2-10 (count==rows invariant):** `pagination.total` PHẢI đếm trong **cùng permission scope** với rows (nếu về sau thêm `permission_query_conditions` cho `Asset Decommission` thì total vẫn khớp drill). KHÔNG dùng `frappe.db.count` (bỏ qua PQC → over-count). Hiện `Asset Decommission` chưa có hook PQC (hooks.py:390) nên role-level DocPerm quyết định; invariant vẫn phải test.
- **BR-14-W2-11 (no email leak):** `responsible_name` = `frappe.db.get_value("User", responsible, "full_name")`; KHÔNG trả `responsible` email ra cột hiển thị (chỉ dùng làm khoá điều hướng/không hiển thị email). Theo user_source policy.
- **BR-14-W2-12 (read-only):** endpoint KHÔNG mutate — không sinh Lifecycle Event / Audit Trail (khác write-path VI.3).

## VII.5. Quyết định kiến trúc (ADR)

### ADR-IMM14-LIST-01: List đi qua DocPerm (get_list) thay vì BaseRepository.list (get_all)
- **Status**: Accepted
- **Date**: 2026-07-02
- **Context**: Mirror `list_compliance_findings` (imm16) dùng `ComplianceFindingRepo.list` → `BaseRepository.list` → `frappe.get_all` (mặc định `ignore_permissions=True`, bỏ qua DocPerm + PQC). Acceptance IMM-14 yêu cầu **KHÔNG ignore_permissions**: hồ sơ giải nhiệm chứa thông tin thanh lý tài sản + `responsible` — không được rò ngoài quyền. `Asset Decommission` có DocPerm read cho 5 vai (Super Admin, Commissioning Manager, Compliance Manager, Commissioning User, Auditor read-only).
- **Decision**: `list_decommissions` gọi `rbac.require("decommission.read")` (cap-gate) **và** liệt kê bằng `frappe.get_list("Asset Decommission", ..., ignore_permissions=False)` (áp DocPerm + PQC). Total đếm trong cùng scope (get_list-based, không `frappe.db.count`).
- **Alternatives**: (a) tái dùng `BaseRepository.list` như imm16 — loại vì dùng `get_all` = bỏ qua DocPerm (vi phạm acceptance + rủi ro rò dữ liệu). (b) Thêm `permission_query_conditions` hook — chưa cần vì DocPerm role-level đã đủ scope cho vòng này; để ROADMAP nếu cần vendor/dept isolation.
- **Consequences**: lệch nhẹ pattern imm16 (đáng, vì tài liệu này chứa dữ liệu nhạy cảm hơn findings). count==rows phải test tường minh (BR-14-W2-10). Nếu Đợt 3 thêm PQC, total-path đã đúng sẵn — không phải refactor.

### ADR-IMM14-LIST-02: Row-click điều hướng về Asset, không mở Closure detail
- **Status**: **Superseded by ADR-IMM14-DETAIL-03 (2026-07-10)** — ~~Accepted 2026-07-02~~
- **Date**: 2026-07-02
- **Context**: Chưa có route/detail-view cho closure record ở vòng này (Never-scope VII.2). Người dùng cần "từ danh sách → xem thiết bị".
- **Decision**: click row → `router.push('/assets/' + row.asset)` (màn asset detail đã tồn tại, IMM-00). Cột "Số hồ sơ" chỉ hiển thị (không phải link tới closure detail).
- **Alternatives**: mở `/decommissions/:name` — loại (chưa build closure detail view; `get_decommission` chưa gắn route → ROADMAP Đợt 3).
- **Consequences**: closure detail view là ROADMAP; nếu Đợt 3 build, đổi target row-click sang closure detail + cột "Số hồ sơ" thành link (không phá vỡ list).
- **⚠️ Superseded (2026-07-10):** vòng 17 build `DecommissionDetailView` (route `/decommissions/:id`) + đổi drill row → biên bản. Lý do đảo quyết định: ADR-IMM14-DETAIL-03 (VIII.5). Giữ ADR này làm lịch sử — KHÔNG xoá.

*Hết Phần VII.*

---

# Phần VIII — Vòng 17: Màn Chi tiết & DUYỆT biên bản giải nhiệm (server-driven CTA) — CHỐT

> **Self-Correction (2026-07-10).** VII.2 (Never-scope) + ADR-IMM14-LIST-02 chốt "KHÔNG trang chi tiết `/decommissions/:name`, row-click → asset". Vòng 17 **đảo quyết định đó**: build `DecommissionDetailView` (route `/decommissions/:id`) render biên bản + gate DUYỆT theo cờ **server-driven `can_approve`** (KHÔNG hardcode docstatus/workflow_state=== — GATE-8/LL-FE-51). Lý do: (a) hồ sơ draft docstatus=0 "mồ côi" (tạo thành công nhưng approve bị 403 do worker cũ / thiếu submit) hiện KHÔNG có bề mặt để approver mở & duyệt lại — chỉ drill về asset là ngõ cụt; (b) tách `create` ≠ `approve` cần một màn đọc-rồi-duyệt độc lập với modal create trên AssetDetail. Endpoint `get_decommission` đã tồn tại (chưa gắn route) → vòng 17 enrich thêm 2 cờ + gắn route. **KHÔNG** đụng schema DocType, **KHÔNG** cấp/nới DocPerm.

## VIII.1. Đề mục & 5 câu hỏi domain

- **WHO HTM stage:** Giai đoạn 6 — Decommission. **WHO §3.8** (register) + **§3.6** (patient-data sanitization gate). Màn chi tiết là surface để người có quyền **đọc biên bản** rồi **ký duyệt** (đóng closure gate) — không phải re-tạo.
- **NĐ98:** hồ sơ thanh lý phải lưu trữ + tra cứu + **có người ký duyệt chịu trách nhiệm** (audit trail). Nút Duyệt sinh lifecycle event `decommissioned` + audit "State Change" (qua write-path VI, KHÔNG nhân bản).
- **Stakeholder owns step:** người **duyệt** = vai có capability `decommission.approve` (DocPerm submit=1: AssetCore Super Admin / Commissioning Manager / Compliance Manager). Người **xem** = mọi vai `decommission.read` (thêm Commissioning User create=1/submit=0 + Auditor read-only).
- **Lifecycle event produced:** GET detail = KHÔNG (read-only). Nút Duyệt = write-path VI (event `decommissioned` do `transition_asset_status` lo). Vòng 17 KHÔNG thêm event mới.
- **Hậu quả nếu data sai:** (a) CTA Duyệt render sai (dead-control) cho user thiếu quyền → click → 403 khó hiểu / hoặc bypass gate; (b) rò `asset` Link-id thô / `responsible` email thô ra UI (PII, user_source policy); (c) `can_approve` lệch SoT với `approve_decommission` → FE cho bấm nhưng BE chặn (drift), hoặc ẩn nút dù duyệt được. → cờ `can_approve` PHẢI dẫn xuất từ **cùng SoT** mà `approve_decommission` enforce.

## VIII.2. Scope-fence (Boundaries)

**Always (In-scope vòng 17):**
- Route FE `/decommissions/:id` → `DecommissionDetailView.vue` (`frontend/src/views/eol/`) render biên bản từ `getDecommission(name)`.
- `get_decommission` (BE) enrich thêm **2 cờ**: `can_approve` (int 0/1) + `approve_blocked_reason` (chuỗi VI, rỗng khi `can_approve=1`). Dẫn xuất từ SoT `_evaluate_approvability(doc)` (04 §X.2) — cùng điều kiện `approve_decommission` enforce.
- CTA "Duyệt giải nhiệm" **chỉ render khi `can_approve===1`** (server-driven). `can_approve=0` → KHÔNG nút + hiện hint = `approve_blocked_reason` (no dead-control, LL-FE-47).
- Drill: `DecommissionListView` row-click → `/decommissions/:id` (biên bản). Link tới asset giữ ở **vị trí phụ** (nút/nhãn "Xem thiết bị" trong màn chi tiết + optional icon-link trong row).
- Hồ sơ draft docstatus=0 mồ côi reachable qua list → mở detail → duyệt được bởi approver.

**Never (Out — giữ nguyên/ROADMAP):**
- KHÔNG hardcode `docstatus===`/`workflow_state===` để gate CTA (GATE-8/LL-FE-51) — chỉ `can_approve===1`.
- KHÔNG thêm/sửa field DocType `Asset Decommission` (schema đủ) — chỉ enrich response.
- KHÔNG cấp/nới DocPerm mới; KHÔNG đổi capability map. Ai duyệt được = DocPerm submit hiện có.
- KHÔNG build nút Huỷ/Cancel/Amend/rollback trên detail (ROADMAP Đợt 3). Vòng 17 chỉ có 1 CTA: Duyệt.
- KHÔNG duplicate logic gate: `can_approve` KHÔNG reimplement field-rule — reuse `validate_before_approve` + atoms terminal/docstatus/capability.
- KHÔNG rò `asset` Link-id thô / `responsible` email thô ra UI (dùng `asset_name` / `responsible_name`).

## VIII.3. GATE chính (đo được) — acceptance

1. Route `/decommissions/:id` tồn tại → `DecommissionDetailView` render: `asset_name` (KHÔNG asset-id thô), `responsible_name` (KHÔNG email thô), `disposal_method` (nhãn VI qua SSoT enum), `decommission_reason`, `patient_data_sanitized` + `sanitization_note`, `risk_classification_snapshot`, badge trạng thái VI (Draft→Bản nháp / Approved→Đã duyệt / Cancelled→Đã huỷ), `decommissioned_on` (format dd/MM/yyyy, NULL→"—").
2. `get_decommission` trả thêm `can_approve` (int 0/1) = `rbac.can('decommission.approve')` **AND** `docstatus==0` **AND** gate tiền-điều-kiện đạt (không terminal record, asset chưa Decommissioned, `validate_before_approve` không raise); kèm `approve_blocked_reason` (chuỗi VI, rỗng ⇔ `can_approve=1`). Invariant: `approve_blocked_reason != "" ⇔ can_approve == 0`.
3. CTA "Duyệt giải nhiệm" render **⇔ `can_approve===1`**; bấm → `approveDecommission(name)` → asset `lifecycle_status=Decommissioned`, badge đổi "Đã duyệt", CTA tự ẩn (refetch detail → `can_approve` về 0 với reason "Hồ sơ đã được duyệt."). `can_approve=0` → KHÔNG nút + hiện hint `approve_blocked_reason`.
4. `DecommissionListView` row-click → `/decommissions/:id` (biên bản). Hồ sơ draft docstatus=0 mồ côi reachable + duyệt được bởi approver. Link asset ở vị trí phụ.
5. **Không hồi quy quyền:** Super Admin / Compliance Manager / Commissioning Manager (submit=1) mở draft → `can_approve=1`, thấy CTA. Commissioning User (create=1/submit=0) mở CÙNG biên bản → xem được, CTA ẩn, `approve_blocked_reason="Bạn không đủ quyền duyệt giải nhiệm."`. KHÔNG cấp/nới DocPerm.
6. TDD xanh THẬT: `bench --site miyano run-tests` (test_imm14) → "Ran N OK"; FE `DecommissionDetailView.ctaGate.test.ts` pass + `npm run typecheck` (prod) 0 error.

## VIII.4. Business rules vòng 17

- **BR-14-W2-13 (can_approve = single SoT):** `can_approve` + `approve_blocked_reason` dẫn xuất từ `_evaluate_approvability(doc)` (04 §X.2). Predicate compose ĐÚNG các atom mà `approve_decommission` enforce: `rbac.can('decommission.approve')` · `docstatus==0` (docstatus 1 → "đã duyệt", 2 → "đã huỷ") · asset chưa Decommissioned · `validate_before_approve(doc)` không raise. KHÔNG viết lại field-rule (reuse hàm validate hiện có, bắt raise → lấy message VI).
- **BR-14-W2-14 (CTA server-driven):** FE gate CTA CHỈ theo `can_approve===1`; KHÔNG `docstatus===`/`workflow_state===` (GATE-8/LL-FE-51). Trạng thái/flag lạ → degrade an toàn = KHÔNG nút (no dead-control).
- **BR-14-W2-15 (no PII leak ở detail):** render `asset_name` (fallback `asset` chỉ khi name rỗng) + `responsible_name`; KHÔNG render `responsible` email / `asset` Link-id thô. Enum `disposal_method` render as-is (SSoT, exempt dịch — LL-FE-53). Trạng thái qua StatusBadge VI (KHÔNG raw EN).
- **BR-14-W2-16 (no new grant):** enrich chỉ ĐỌC (`rbac.can` = boolean, không raise; `frappe.has_permission`). KHÔNG đổi DocPerm/capability map. `approve_decommission` giữ `rbac.require('decommission.approve')` (cap-403 nếu POST khi thiếu quyền) — FE ẩn nút chỉ là UX, BE vẫn là SoT.

## VIII.5. Quyết định kiến trúc (ADR)

### ADR-IMM14-DETAIL-03: Build DecommissionDetailView + drill row → biên bản (supersedes LIST-02)
- **Status**: Accepted
- **Date**: 2026-07-10
- **Context**: ADR-IMM14-LIST-02 (row-click → asset, KHÔNG detail view) tạo ngõ cụt: hồ sơ draft docstatus=0 "mồ côi" (create thành công nhưng approve bị 403 worker-cũ / user thiếu submit) không có bề mặt để approver mở & duyệt lại. `create` (modal trên AssetDetail) ≠ `approve` cần màn đọc-rồi-duyệt riêng. `get_decommission` đã tồn tại nhưng chưa gắn route.
- **Decision**: build `views/eol/DecommissionDetailView.vue` + route `/decommissions/:id` (cap `decommission.read`). `DecommissionListView` row-click → `/decommissions/:id`. Link tới asset chuyển xuống **vị trí phụ** (nút "Xem thiết bị" trong detail; row vẫn có thể có icon-link phụ tới asset).
- **Alternatives**: (a) giữ LIST-02 (drill→asset) — loại: ngõ cụt cho draft mồ côi, không tách create/approve. (b) thêm nút Approve ngay trong list row — loại: nút hành động submit trong bảng đọc dễ mis-click + không có chỗ đọc đủ thông tin biên bản trước khi ký.
- **Consequences**: route mới + view mới + test mới. Drill đổi target (list test cập nhật: row-click assert `/decommissions/:id` thay `/assets/:asset`). Không phá gate/RBAC (chỉ đọc). LIST-02 superseded (giữ lịch sử).

### ADR-IMM14-APPROVE-04: can_approve dẫn xuất từ SoT chung `_evaluate_approvability` (no duplicate logic)
- **Status**: Accepted
- **Date**: 2026-07-10
- **Context**: Acceptance yêu cầu CTA server-driven (GATE-8/LL-FE-51) — FE KHÔNG hardcode docstatus/workflow_state===. `get_decommission` phải phát `can_approve` phản ánh ĐÚNG những gì `approve_decommission` sẽ enforce (nếu lệch → FE cho bấm nhưng BE chặn, hoặc ẩn nút dù duyệt được). Mẫu có sẵn: `services/imm05.py:273` (`data["can_approve"]=int(rbac.can("doc.approve"))`) + `DocumentDetailView.vue` gate `can_approve===1`.
- **Decision**: factor `_evaluate_approvability(doc) -> tuple[int, str]` trong `services/imm14.py` làm **SoT duy nhất**. Predicate reuse: `rbac.can('decommission.approve')` + guard docstatus (0/1/2) + terminal-asset + gọi `validate_before_approve(doc)` trong try/except (KHÔNG copy field-rule). `get_decommission` gọi predicate → set 2 cờ. `approve_decommission` giữ enforcement qua `doc.submit()` (controller `validate` = `validate_before_approve`) + guard terminal/docstatus hiện có — **cùng atoms** predicate dùng ⇒ không drift. Reason VI resolve qua `format_message(MSG.*, ctx)` (registry, KHÔNG hardcode chuỗi).
- **Alternatives**: (a) FE tự suy `can_approve` từ docstatus — loại (dead-gate, drift, vi phạm GATE-8). (b) duplicate điều kiện trong `get_decommission` — loại (2 nơi sửa → lệch). (c) chạy thật `doc.submit()` trong get để test-approvability — loại (side-effect trong GET, sai HTTP-verb semantics; dùng `validate_before_approve` read-only thay thế).
- **Consequences**: thêm 3 MSG entry (no-permission / already-approved / cancelled) vào registry. `get_decommission` chạy `validate_before_approve` (read-only, không mutate) mỗi lần đọc — chi phí nhỏ (in-memory field check). Predicate là điểm mở rộng khi Đợt 3 thêm điều kiện duyệt (SoD…) → sửa 1 nơi.

*Hết Phần VIII.*

---

*Hết file 02 — IMM-14 Analysis & Design. Phần I–V = thiết kế đầy đủ Đợt 3; Phần VI = write-path CHỐT vòng 2; Phần VII = read/list surface CHỐT vòng 2 (2026-07-02); Phần VIII = detail-view + server-driven approve gate CHỐT vòng 17 (2026-07-10).*


---

# Phần P1-E4 — Thanh lý, tiêu hủy theo pháp luật tài sản công và thiết bị bức xạ (G8-03, G8-06) · bổ sung 15/12/2026

| Mục | Giá trị |
|---|---|
| Epic | **E4** — Thanh lý, tiêu hủy theo pháp luật tài sản công; thiết bị bức xạ (tài liệu COO 14/12/2026 §5, §10.3, §11.1, §11.5) |
| Mã yêu cầu | **G8-03** (thủ tục NĐ 186/2025), **G8-06** (thiết bị bức xạ) |
| Đợt | **Đợt 4**, 04–06/2027, song song Đợt 3 (PLAN §3). Phụ thuộc Hospital Profile (Đợt 0) và adapter kế toán / Cost Entry (E5, Đợt 3) |
| Nguồn | NĐ 186/2025/NĐ-CP Đ13, Đ20–Đ21, Đ23–Đ33, Đ58–Đ60; TT 120/2025/TT-BTC (mẫu 01/TSC-XLTS, 02/TSC-BBGN); NĐ 98/2021 Đ64; Luật Năng lượng nguyên tử 94/2025/QH15 + NĐ 332/2025; TT 141/2025/TT-BTC Phụ lục 1; Luật BVDLCN 91/2025; WHO *Decommissioning medical devices* (2019) §3, §4 |
| Trạng thái | **Spec đã chốt nghiệp vụ, chưa code.** Điểm mở ở §P1-E4.12 đã chốt 15/12/2026 theo đề xuất BA (user duyệt) |
| Quan hệ với Phần I–VIII file này | Phần VI–VIII (vòng 2, vòng 17) là MVP "hồ sơ giải nhiệm" một bước duyệt (Draft → Approved). E4 **thay** workflow đó bằng workflow pháp lý nhiều bước nhưng **giữ** DocType `Asset Decommission`, cổng `assert_decommission_gate`, `transition_asset_status` và API đọc. BR-14-W2-01…16 còn hiệu lực trừ chỗ BR-14-09…40 dưới đây ghi "thay" |

## P1-E4.1 Mục tiêu

- **G8-03.** Hồ sơ xử lý thiết bị hết sử dụng phải đi đúng thủ tục NĐ 186/2025 khi bệnh viện là đơn vị công lập (NĐ98 Đ64): đề nghị → hội đồng → quyết định của cấp có thẩm quyền trong **20 ngày làm việc** → thực hiện trong **30 ngày** → ghi giảm sổ trong **30 ngày**. Tách rõ các hình thức khác nhau về pháp lý (thanh lý, tiêu hủy, bán, điều chuyển, chuyển giao nguồn bức xạ); bỏ các giá trị không phải hình thức xử lý (`Trade-in`, `Lưu trữ`, `Donation` chiều cho đi).
- **G8-06.** Thiết bị có nguồn phóng xạ hoặc phát tia X không được bán hay phá dỡ như thiết bị thường: phải có khai báo cơ quan quản lý an toàn bức xạ, xử lý nguồn và xác nhận của người phụ trách an toàn bức xạ.
- Bệnh viện ngoài công lập (`public_asset_rules_apply = 0`) dùng quy trình duyệt nội bộ rút gọn, nhưng **vẫn giữ** quy tắc bức xạ và xoá dữ liệu người bệnh (COO §11.5).
- Huỷ hồ sơ phải **hoàn trạng thái tài sản** (hiện `on_decommission_cancel` để nguyên, `imm14.py:240`).

## P1-E4.2 Tác nhân

Theo D3: role theo miền, persona là Role Profile (`setup/role_profile_catalog.py`). Không tạo role mới.

| Persona (COO §5.2) | Thực thi | Việc làm |
|---|---|---|
| Khoa sử dụng | Role Profile "Trưởng khoa lâm sàng" → `Disposal User` (chỉ tạo và đọc hồ sơ thiết bị của khoa mình) | Lập đề nghị ngừng sử dụng (Draft) |
| Biomed Engineer | "Kỹ thuật viên" / "Trưởng xưởng kỹ thuật" → `Disposal User` | Đánh giá kỹ thuật, ước tính chi phí sửa, khử nhiễm, xoá dữ liệu, ghi phụ tùng thu hồi |
| Hội đồng thanh lý | Không có role riêng. Thư ký hội đồng = `Disposal Manager` ("Trưởng phòng VT-TTBYT") ghi kết luận và đính kèm biên bản họp hội đồng (OQ-E4-06) | Đề xuất hình thức, xác định giá trị đánh giá lại |
| Kế toán tài sản | `Asset Accountant` (role chuyên trách, gán trực tiếp) | Xác nhận nguyên giá, hao mòn, giá trị còn lại; ghi giảm; ghi tiền thu |
| Giám đốc / cấp trên theo phân cấp | Quyết định ký ngoài hệ thống; `Disposal Manager` nhập số, ngày, file quyết định (OQ-E4-06) | Quyết định xử lý |
| Người phụ trách an toàn bức xạ | `Radiation Safety Officer` (role chuyên trách) | Duy nhất được xác nhận bước Radiation Clearance |
| Hệ thống | scheduler | Nhắc quá hạn 20 ngày làm việc / 30 ngày / 30 ngày; gợi ý lập hồ sơ |

## P1-E4.3 Dữ liệu (đặc tả nghiệp vụ; schema kỹ thuật ở 04 §P1-E4.1)

**a) Bảng phân cấp thẩm quyền `IMM Disposal Authority Rule`** — bảng con của `IMM Hospital Profile.disposal_authority_rules` (COO §11.1, Q1). Mỗi dòng: `disposal_type`, khoảng `min/max_original_cost`, khoảng `min/max_revalued`, `authority_level` (`Thủ trưởng đơn vị` / `Cơ quan quản lý cấp trên` / `Bộ trưởng / Chủ tịch UBND tỉnh`), `legal_reference`, `effective_from`, `effective_to`, `decision_file` (quyết định phân cấp của cơ quan chủ quản).

**b) Mở rộng `Asset Decommission`** — giữ nguyên văn danh sách trường COO §5.3b, cộng các trường kỹ thuật cần cho thiết kế:

| Nhóm | Trường | Nguồn |
|---|---|---|
| Thủ tục | `procedure_type` (`Tài sản công (NĐ 186/2025)` / `Duyệt nội bộ`) — chụp từ hồ sơ bệnh viện lúc tạo, không đổi sau đó | Thiết kế (ADR-IMM14-E4-01) |
| Hình thức | `disposal_type` (thay `disposal_method`), `liquidation_form`, `liquidation_ground`, `destruction_ground` (Tiêu hủy), `transfer_ref` (Điều chuyển → `Asset Transfer` External) | COO §5.3b; Đ20–Đ21, Đ32–Đ33 |
| Giá trị | `original_cost`, `accumulated_wear`, `net_book_value` (chụp từ `AC Asset`), `reference_new_price` (khi không xác định được nguyên giá), `estimated_repair_cost`, `repair_cost_ratio`, `revalued_amount`, `valuation_file`, `sale_method`, `authority_level`, `authority_rule_ref` | COO §5.3b; Đ28 |
| Hồ sơ, hạn | `dossier_no` (gom nhiều thiết bị vào một văn bản đề nghị, ADR-IMM14-E4-03), `proposal_file` (01/TSC-XLTS), `committee_minutes_file`, `committee_conclusion`, `dossier_complete_date`, `decision_due_date`, `decision_outcome` (`Chấp thuận` / `Không chấp thuận`), `decision_no`, `decision_date`, `decision_file`, `execution_due_date`, `execution_done_date`, `writeoff_due_date`, `writeoff_date` | COO §5.3b; Đ29 |
| Thực hiện | `proceeds_amount`, `disposal_cost`, `proceeds_handling`, `buyer`, `contract_ref` (gói thầu khi đổi cũ lấy mới), `handover_minutes` (02/TSC-BBGN), `decontaminated`, `decontamination_note`, `patient_data_sanitized`, `sanitization_note`, `recovered_parts` (bảng con) | COO §5.3b, quy tắc 9 |
| Bức xạ | `is_radiation_device` (Read Only, suy ra), `radiation_license_no` (fetch từ `Asset Commissioning`), `radiation_source_type`, `source_serial`, `source_activity`, `radiation_action`, `receiving_org`, `receiving_org_license_no`, `regulator_notification_date`, `regulator_notification_file`, `license_amendment_file`, `radiation_officer`, `radiation_cleared_on` | COO §5.3c |
| Huỷ | `cancel_reason`, `revocation_file` (văn bản thu hồi quyết định, khi huỷ sau quyết định chấp thuận) | COO §5.4.10 |

**c) Bảng con `IMM Disposal Recovered Part`**: `spare_part` (Link `AC Spare Part`, tạo mới nếu chưa có), `qty`, `condition`, `estimated_value`, `handling` (`Nhập kho dùng tiếp` / `Bán theo Đ13`), `sale_method` (tính như BR-14-15 với ngưỡng Đ13), `stock_entry_ref`.

**d) `IMM Hospital Profile`** thêm: `governing_level`, `autonomy_level`, `default_proceeds_handling` (COO §11.1, chưa có trong code), `disposal_authority_rules` (bảng a).

**e) `IMM Legal Parameter`** thêm dòng (không viết cứng mốc trong code, COO §5.4.3):

| `param_code` | Giá trị khởi tạo | `legal_reference` |
|---|---|---|
| `REPAIR_COST_RATIO_ALERT_PCT` | 30 (**dùng lại** dòng E5 đã có) | NĐ 186/2025 Đ28 |
| `DISPOSAL_DIRECT_SALE_MAX_REVALUED` | 10.000.000 | NĐ 186/2025 Đ31 |
| `DISPOSAL_LISTED_PRICE_MAX_REVALUED` | 50.000.000 | NĐ 186/2025 Đ31 |
| `DISPOSAL_LISTED_PRICE_MAX_ORIGINAL` | 500.000.000 | NĐ 186/2025 Đ31 |
| `DISPOSAL_PARTS_DIRECT_SALE_MAX` | 10.000.000 | NĐ 186/2025 Đ13 |
| `DISPOSAL_PARTS_AUCTION_MIN` | 50.000.000 | NĐ 186/2025 Đ13 |
| `DISPOSAL_DECISION_WORKING_DAYS` | 20 | NĐ 186/2025 Đ29 |
| `DISPOSAL_EXECUTION_DAYS` | 30 | NĐ 186/2025 Đ29 |
| `DISPOSAL_WRITEOFF_DAYS` | 30 | NĐ 186/2025 Đ29 |
| `DISPOSAL_SUGGEST_OOS_DAYS` | 90 | COO §5.6 |

## P1-E4.4 Quy tắc nghiệp vụ

Mã tiếp nối BR-14-08. "COO §5.4.n" = quy tắc thứ n của COO §5.4.

| Mã | Quy tắc | Nguồn |
|---|---|---|
| **BR-14-09** | Không tạo `Asset Decommission` khi hồ sơ bệnh viện chưa hoàn chỉnh (`require_complete_profile`). `procedure_type` lấy từ `public_asset_rules_apply` lúc tạo và **không đổi** suốt vòng đời hồ sơ, kể cả khi hồ sơ bệnh viện đổi sau đó. | COO §11.1, §11.5 |
| **BR-14-10** | `disposal_type` ∈ {`Thanh lý`, `Tiêu hủy`, `Bán`, `Điều chuyển`, `Chuyển giao nguồn bức xạ`}; thay `disposal_method` (**thay** BR-14-W2-02 phần danh sách giá trị). `Donation`, `Trade-in`, `Lưu trữ` không còn là lựa chọn. | COO §5.3b, §5.4.9 |
| **BR-14-11** | `disposal_type = Thanh lý` bắt buộc `liquidation_form` (`Phá dỡ, hủy bỏ` / `Bán`) và `liquidation_ground`. `Tiêu hủy` bắt buộc `destruction_ground`. `Điều chuyển` bắt buộc `transfer_ref` trỏ `Asset Transfer` loại External của đúng tài sản. | COO §5.1, §5.3b |
| **BR-14-12** | `liquidation_ground = Hư hỏng, chi phí sửa > 30% nguyên giá`: bắt buộc `estimated_repair_cost`; `repair_cost_ratio = estimated_repair_cost / original_cost × 100` (nếu `original_cost` = 0 thì chia cho `reference_new_price`, thiếu cả hai thì chặn). Tỷ lệ **không lớn hơn** `REPAIR_COST_RATIO_ALERT_PCT` → chặn, thông báo nêu NĐ 186/2025 Đ28 và gợi ý tiếp tục sửa. | COO §5.4.1 |
| **BR-14-13** | `liquidation_ground = Hết thời gian sử dụng theo chế độ`: so số năm từ `AC Asset.commissioning_date` (mốc nghiệm thu, Q2) đến ngày lập với `useful_life_years`. Chưa đủ → **cảnh báo** (không chặn), bắt buộc `ground_note` nêu lý do. | COO §5.4.2; TT 141/2025 PL1 |
| **BR-14-14** | `original_cost`, `accumulated_wear`, `net_book_value` chụp từ `AC Asset` (`gross_purchase_amount`, `accumulated_depreciation`, `current_book_value`) lúc tạo và làm mới mỗi lần lưu cho tới khi rời `Committee Review`; sau đó khoá. `Asset Accountant` xác nhận bằng chuyển trạng thái của mình ở bước Written Off. | COO §5.3b |
| **BR-14-15** | `sale_method` (khi `liquidation_form = Bán` hoặc `disposal_type = Bán`): `revalued_amount` < `DISPOSAL_DIRECT_SALE_MAX_REVALUED` → `Bán chỉ định`; `original_cost` < `DISPOSAL_LISTED_PRICE_MAX_ORIGINAL` **và** `revalued_amount` trong [`DIRECT_SALE_MAX`, `LISTED_PRICE_MAX_REVALUED`) → `Niêm yết giá`; còn lại → `Đấu giá`. Bắt buộc `revalued_amount` + `valuation_file` trước khi rời Committee Review. | COO §5.1, §5.4.3; Đ31 (áp cả Đ58: OQ-E4-04) |
| **BR-14-16** | Phụ tùng thu hồi `handling = Bán theo Đ13`: `sale_method` theo ngưỡng Đ13 (≥ `DISPOSAL_PARTS_AUCTION_MIN` đấu giá; [`PARTS_DIRECT_SALE_MAX`, `PARTS_AUCTION_MIN`) niêm yết; < `PARTS_DIRECT_SALE_MAX` chỉ định). `Nhập kho dùng tiếp` → tạo phiếu nhập `AC Spare Part Stock` khi hồ sơ sang Executed. | COO §5.1, §5.3b |
| **BR-14-17** | `authority_level` lấy từ dòng `IMM Disposal Authority Rule` còn hiệu lực tại ngày lập, khớp `disposal_type` và các khoảng giá trị. Nhiều dòng khớp → lấy cấp **cao nhất**. Không dòng nào khớp → chặn rời Committee Review, thông báo "Chưa khai báo phân cấp thẩm quyền cho hình thức X, giá trị Y" (OQ-E4-03). Chỉ áp khi `procedure_type = Tài sản công`. | COO §5.4.4, §11.5 |
| **BR-14-18** | `authority_level ≠ Thủ trưởng đơn vị` → workflow đi qua `Awaiting Superior Decision`; quyết định chỉ nhập bằng `decision_no`, `decision_date`, `decision_file` của cấp trên. | COO §5.4.4 |
| **BR-14-19** | Không vào `Decided` (submit, docstatus 1) khi thiếu `decision_no`, `decision_date`, `decision_file` hoặc `decision_outcome`. `decision_outcome = Không chấp thuận` → `Rejected`. | COO §5.4.5, §5.5 |
| **BR-14-20** | Hạn: `decision_due_date = add_working_days(dossier_complete_date, DISPOSAL_DECISION_WORKING_DAYS)` theo ngày lễ trong `IMM Hospital Profile.holidays` (`services/shared/working_days.py`, không dùng Holiday List ERPNext — D1); `execution_due_date = decision_date + DISPOSAL_EXECUTION_DAYS` ngày lịch; `writeoff_due_date = execution_done_date + DISPOSAL_WRITEOFF_DAYS` ngày lịch. Chỉ tính khi `procedure_type = Tài sản công`. Bắt buộc `dossier_complete_date` khi vào `Proposal Submitted`. | COO §5.1, §10.1.5 |
| **BR-14-21** | Thiết bị bức xạ: `is_radiation_device = 1` khi `IMM Device Model.is_radiation_device` **hoặc** `AC Asset Category.has_radiation` **hoặc** `Asset Commissioning.is_radiation_device` (của phiếu đã mint tài sản). Khi bật: bắt buộc nhóm trường bức xạ; nhánh `Radiation Clearance` bắt buộc. | COO §5.3c |
| **BR-14-22** | Thiết bị bức xạ: chặn chọn `liquidation_form` ∈ {`Bán`, `Phá dỡ, hủy bỏ`} và `disposal_type = Bán` khi `radiation_action` chưa hoàn tất (`radiation_cleared_on` trống) **và** chưa có `regulator_notification_file`. Thông báo nêu Luật NLNT 94/2025, NĐ 332/2025. | COO §5.4.6, §5.1 G8-06 |
| **BR-14-23** | Chỉ `Radiation Safety Officer` chuyển `Radiation Clearance → Executed`; khi chuyển ghi `radiation_officer` = người thao tác, `radiation_cleared_on` = hôm nay. Bắt buộc `regulator_notification_file`; `radiation_action` ∈ {`Trả nhà cung cấp`, `Chuyển giao cho tổ chức có giấy phép`} bắt buộc thêm `receiving_org` + `receiving_org_license_no`; có giấy phép tiến hành công việc bức xạ thì bắt buộc `license_amendment_file`. Không vào `Completed` khi thiếu xác nhận này. | COO §5.4.6 |
| **BR-14-24** | Dữ liệu người bệnh: `IMM Device Model.stores_patient_data = 1` **hoặc** rủi ro High/Critical (giữ BR-14-W2-03) → bắt buộc `patient_data_sanitized = 1` + `sanitization_note` trước khi vào `Executed` (mọi hình thức, kể cả phá dỡ). Áp cả quy trình rút gọn. | COO §5.4.7, §11.5; Luật BVDLCN 91/2025 |
| **BR-14-25** | Khử nhiễm: bắt buộc `decontaminated = 1` trước khi vào `Executed` (W-Decommissioning §4). | COO §5.3b |
| **BR-14-26** | Khoá sử dụng trong lúc chờ xử lý: khi hồ sơ vào `Decided` với `Chấp thuận` (hoặc `Approved` ở quy trình rút gọn), đặt `AC Asset Service Hold` nguồn `Asset Decommission`, lý do "Chờ xử lý" → tài sản `Out of Service` (`out_of_service_reason = Chờ xử lý`). Trước bước này thiết bị giữ nguyên trạng thái (OQ-E4-05). | COO §5.4.9; §10.1.2 |
| **BR-14-27** | `Completed`: gọi `transition_asset_status(asset, Decommissioned, root_doctype="Asset Decommission")`; gỡ mọi khoá; vô hiệu mọi lịch PM, hiệu chuẩn, kiểm định tương lai của tài sản; hao mòn không tính từ **kỳ sau** tháng của `writeoff_date`; ghi `Asset Lifecycle Event` `decommissioned`. | COO §5.4.8 |
| **BR-14-28** | Cổng `assert_decommission_gate` (**thay** BR-14-W2-01 phần điều kiện): cho qua khi có `Asset Decommission` của tài sản ở `workflow_state = Completed` (hoặc đang chuyển sang Completed trong cùng transaction). Không còn dùng `docstatus = 1` vì docstatus 1 nay bắt đầu từ `Decided`. Giữ nhánh E6b "trả chủ sở hữu" (`is_owner_return`) và chặn tạo hồ sơ cho thiết bị bên thứ ba (`assert_disposable`). | Thiết kế; OQ-E6b-03 |
| **BR-14-29** | Mỗi chuyển trạng thái ghi `IMM Audit Trail` (chuỗi băm). Sự kiện vòng đời: `Disposal Decided` khi vào `Decided` (Chấp thuận) hoặc `Approved` (rút gọn); `decommissioned` khi `Completed`; `State Change` khi đặt/gỡ khoá. | COO §10.1.4 |
| **BR-14-30** | Huỷ (**thay** BR-14-W2-13 "cancel giữ nguyên trạng thái"): (a) trước `Decided`: chuyển `Withdrawn`, bắt buộc `cancel_reason`; (b) từ `Decided`/`Awaiting Superior Decision`…`Executing`: cancel (docstatus 2), bắt buộc `cancel_reason`, và bắt buộc `revocation_file` khi `decision_outcome = Chấp thuận`; (c) từ `Radiation Clearance` trở đi (thiết bị đã rời đi hoặc đã phá dỡ): **không cho huỷ**, sửa sai bằng amend. Huỷ ở (a)/(b) gỡ khoá nguồn `Asset Decommission` (`release_holds`); nếu tài sản không còn khoá nào thì gọi `transition_asset_status(→ Active)` (cổng `imm00` chỉ cho về Active khi mọi khoá đã gỡ), còn khoá khác thì giữ `Out of Service` với lý do của khoá còn lại; ghi audit nêu trạng thái trước/sau. | COO §5.4.10 |
| **BR-14-31** | Không xoá hồ sơ đã có `decision_no` (chặn `on_trash`). Hồ sơ `Draft` chưa từng rời Draft được xoá bởi người tạo. | COO §5.4.10 |
| **BR-14-32** | Đổi cũ lấy mới: ghi `disposal_type = Bán`, `buyer` = nhà thầu, `contract_ref` = gói thầu (`AC Purchase` / `IMM Procurement Decision`). Tặng tài sản công cho đơn vị khác: `Điều chuyển`. Chờ xử lý không lập hồ sơ: dùng khoá thủ công lý do "Chờ xử lý". | COO §5.4.9 |
| **BR-14-33** | `proceeds_handling` mặc định = `IMM Hospital Profile.default_proceeds_handling`, sửa được theo quyết định. Bắt buộc khi `proceeds_amount > 0` trước Written Off. | COO §5.3b; Q8 |
| **BR-14-34** | Vào `Written Off` chỉ bởi `Asset Accountant`; bắt buộc `writeoff_date`. Sinh Journal Entry Draft ghi giảm (và bút toán tiền thu nếu `proceeds_amount > 0`) qua adapter kế toán E5 (COO §11.2c); thiếu ánh xạ tài khoản → vẫn chuyển, cảnh báo kế toán (COO §11.2e). Cancel hồ sơ không xảy ra sau Written Off (BR-14-30c). | COO §5.5, §11.2 |
| **BR-14-35** | Quy trình rút gọn (`procedure_type = Duyệt nội bộ`): không có Committee Review / Proposal Submitted / hạn 20-30-30 / phân cấp / mẫu 01-02 TSC; `Approved` bắt buộc `decision_file` nội bộ (biên bản duyệt). Vẫn áp BR-14-10…13, 21…27, 29…31, 34. | COO §11.5 |
| **BR-14-36** | Một tài sản chỉ có một hồ sơ mở (docstatus 0 hoặc 1 chưa ở trạng thái cuối) — giữ BR-14-W2-07, mở rộng "trạng thái cuối" = `Completed`, `Rejected`, `Withdrawn`, `Cancelled`. | BR-14-W2-07 |
| **BR-14-37** | Hằng ngày: nhắc `Disposal Manager` khi quá `decision_due_date`, `execution_due_date`; nhắc `Asset Accountant` khi quá `writeoff_due_date`; mỗi hồ sơ mỗi mốc nhắc 1 lần/ngày, tối đa đến khi qua bước. | COO §5.6 |
| **BR-14-38** | Hằng tháng (ngày 1): danh sách gợi ý lập hồ sơ = tài sản đã đủ `useful_life_years` **hoặc** `Out of Service` liên tục quá `DISPOSAL_SUGGEST_OOS_DAYS` ngày, chưa có hồ sơ mở; gửi `Disposal Manager`. | COO §5.6 |
| **BR-14-39** | Mọi thông báo chặn nêu tên văn bản và điều khoản (COO §10.4). | COO §10.4 |
| **BR-14-40** | Thiết bị thuộc thông báo thu hồi đang mở (E8, `open_recall = 1`) vẫn lập hồ sơ được, nhưng không vào `Executed` khi dòng `IMM Recall Asset Action` chưa đóng (BR-10-14: trả lại theo thu hồi rồi mới xử lý tài sản công). | BR-10-14 |

## P1-E4.5 Workflow `Asset Decommission` (thay workflow 3 trạng thái)

Nguyên văn COO §5.5: Draft (khoa đề nghị) → Technical Assessment (Biomed) → Committee Review (Hội đồng) → Proposal Submitted (đã gửi hồ sơ, đếm 20 ngày làm việc) → Decided → Executing (đếm 30 ngày) → Executed → Written Off (kế toán ghi giảm) → Completed. Nhánh: Committee Review → Rejected; Decided (không chấp thuận) → Rejected. Nhánh bức xạ thêm trạng thái Radiation Clearance giữa Executing và Executed. Bổ sung theo COO §5.4.4 (`Awaiting Superior Decision`), §11.5 (rút gọn) và BR-14-30 (`Withdrawn`).

```mermaid
stateDiagram-v2
    [*] --> Draft: Khoa / Biomed lập (BR-14-09)
    Draft --> TechnicalAssessment: Gửi đánh giá
    Draft --> Withdrawn: Rút (BR-14-30a)

    state "Tài sản công (NĐ 186)" as PUB {
        TechnicalAssessment --> CommitteeReview: Biomed xong đánh giá (BR-14-11/12/13)
        CommitteeReview --> TechnicalAssessment: Trả lại
        CommitteeReview --> Rejected: Hội đồng không đề xuất xử lý
        CommitteeReview --> ProposalSubmitted: Có giá trị đánh giá lại, sale_method, authority (BR-14-15/17)
        ProposalSubmitted --> Decided: Thủ trưởng đơn vị — submit (BR-14-19)
        ProposalSubmitted --> AwaitingSuperior: authority ≠ Thủ trưởng (BR-14-18)
        AwaitingSuperior --> Decided: Nhập quyết định cấp trên — submit
        Decided --> Rejected: decision_outcome = Không chấp thuận
        Decided --> Executing: Chấp thuận — đặt khoá (BR-14-26)
        Executing --> RadiationClearance: is_radiation_device
        Executing --> Executed: Không bức xạ (BR-14-24/25)
    }

    state "Duyệt nội bộ (rút gọn)" as INT {
        TechnicalAssessment --> Approved: Disposal Manager — submit (BR-14-35)
        Approved --> RadiationClearance: is_radiation_device
        Approved --> Executed: Không bức xạ
    }

    RadiationClearance --> Executed: Radiation Safety Officer (BR-14-23)
    Executed --> WrittenOff: Asset Accountant (BR-14-34)
    WrittenOff --> Completed: Disposal Manager — Decommissioned (BR-14-27)
    Completed --> [*]
    Rejected --> [*]
    Withdrawn --> [*]
```

| Trạng thái | docstatus | Ai chuyển đi | Ghi chú |
|---|---|---|---|
| Draft | 0 | `Disposal User` | |
| Technical Assessment | 0 | `Disposal User` (Biomed) → Committee Review; `Disposal Manager` → Approved (rút gọn) | |
| Committee Review | 0 | `Disposal Manager` | Chỉ tài sản công |
| Proposal Submitted | 0 | `Disposal Manager` | Đồng hồ 20 ngày làm việc bắt đầu từ `dossier_complete_date` |
| Awaiting Superior Decision | 0 | `Disposal Manager` | Chỉ khi `authority_level ≠ Thủ trưởng đơn vị` |
| Decided / Approved | 1 | `Disposal Manager` | Submit; `Disposal Decided` |
| Executing | 1 | `Disposal Manager` / `Disposal User` | Đồng hồ 30 ngày |
| Radiation Clearance | 1 | `Radiation Safety Officer` | Chỉ thiết bị bức xạ |
| Executed | 1 | `Asset Accountant` | `execution_done_date` bắt buộc |
| Written Off | 1 | `Disposal Manager` | Đồng hồ 30 ngày đã dừng ở `writeoff_date` |
| Completed | 1 | — | Cuối; tài sản `Decommissioned` |
| Rejected | 0 (từ Committee Review) / 1 (từ Decided) | — | Cuối |
| Withdrawn | 0 | — | Cuối, BR-14-30a |
| Cancelled | 2 | — | BR-14-30b |

## P1-E4.6 Use case bổ sung

| UC | Tên | Actor chính |
|---|---|---|
| UC-14-E4-01 | Lập đề nghị xử lý thiết bị (từ màn tài sản hoặc từ danh sách gợi ý BR-14-38) | Trưởng khoa / Biomed |
| UC-14-E4-02 | Đánh giá kỹ thuật: căn cứ, chi phí sửa, khử nhiễm, xoá dữ liệu, phụ tùng thu hồi | Biomed |
| UC-14-E4-03 | Hội đồng kết luận: hình thức, giá trị đánh giá lại, phương thức bán, thẩm quyền | Disposal Manager (thư ký hội đồng) |
| UC-14-E4-04 | Gom hồ sơ nhiều thiết bị, in 01/TSC-XLTS, gửi cấp quyết định | Disposal Manager |
| UC-14-E4-05 | Nhập quyết định (đơn vị hoặc cấp trên), hệ thống khoá thiết bị | Disposal Manager |
| UC-14-E4-06 | Thực hiện xử lý, bàn giao (02/TSC-BBGN), ghi tiền thu | Disposal Manager / Biomed |
| UC-14-E4-07 | Xác nhận an toàn bức xạ | Radiation Safety Officer |
| UC-14-E4-08 | Ghi giảm sổ, sinh bút toán | Asset Accountant |
| UC-14-E4-09 | Hoàn tất hồ sơ, thiết bị Decommissioned | Disposal Manager |
| UC-14-E4-10 | Rút / huỷ hồ sơ, hoàn trạng thái thiết bị | Disposal User / Disposal Manager |
| UC-14-E4-11 | Nhắc quá hạn, gợi ý lập hồ sơ hằng tháng | Hệ thống |
| UC-14-E4-12 | Khai báo phân cấp thẩm quyền trong hồ sơ bệnh viện | Quản trị / Data Manager |

## P1-E4.7 Báo cáo và mẫu in (COO §5.7)

| Mã | Tên | Nguồn dữ liệu | Ghi chú |
|---|---|---|---|
| PF-E4-01 | Văn bản đề nghị xử lý tài sản — mẫu **01/TSC-XLTS** (TT 120/2025/TT-BTC) | Các hồ sơ cùng `dossier_no`: danh sách thiết bị, nguyên giá, hao mòn, giá trị còn lại, hình thức đề nghị | Chỉ `procedure_type = Tài sản công`; phiên bản mẫu qua `IMM Report Template` khi có (COO §11.3) |
| PF-E4-02 | Biên bản bàn giao, tiếp nhận — mẫu **02/TSC-BBGN** | Một hồ sơ: bên giao, `buyer`/`receiving_org`, thiết bị, giá trị, tình trạng | Bán, Điều chuyển, Chuyển giao nguồn bức xạ |
| PF-E4-03 | Báo cáo ngừng sử dụng theo W-Decommissioning §3 | Lý do, tình trạng, khử nhiễm, xử lý dữ liệu, hình thức, bên nhận | Mọi hồ sơ, cả quy trình rút gọn |
| RP-E4-01 | Sổ theo dõi tiền thu thanh lý, bán tài sản | `proceeds_amount`, `disposal_cost`, `proceeds_handling` theo kỳ | Script report |
| RP-E4-02 | Hồ sơ xử lý đang mở theo hạn | Trạng thái, các hạn, số ngày còn lại / quá hạn | Dùng cho dashboard Trưởng phòng VT-TTBYT |

## P1-E4.8 KPI

| KPI | Công thức | Mục tiêu đề xuất |
|---|---|---|
| KPI-E4-01 Tỷ lệ quyết định đúng hạn | Số hồ sơ có `decision_date ≤ decision_due_date` / số hồ sơ đã Decided trong kỳ | ≥ 95% (cấp trên quyết định: chỉ theo dõi, không chấm điểm bệnh viện) |
| KPI-E4-02 Tỷ lệ thực hiện đúng hạn | `execution_done_date ≤ execution_due_date` / số hồ sơ Executed | ≥ 95% |
| KPI-E4-03 Tỷ lệ ghi giảm đúng hạn | `writeoff_date ≤ writeoff_due_date` / số hồ sơ Written Off | 100% |
| KPI-E4-04 Thời gian chu trình | Trung vị (Completed − tạo) theo hình thức | Theo dõi |
| KPI-E4-05 Thiết bị bức xạ có xác nhận an toàn | Hồ sơ bức xạ Completed có `radiation_cleared_on` / hồ sơ bức xạ Completed | 100% (bất biến) |

## P1-E4.9 Phụ thuộc chéo

| Phụ thuộc | Vì sao | Trạng thái (15/12/2026) |
|---|---|---|
| Đợt 0 — `IMM Hospital Profile` + `require_complete_profile` + `holidays` + `working_days` | BR-14-09, BR-14-20 | **Có** (`services/hospital_profile.py:161`, `services/shared/working_days.py:66`). Thiếu `governing_level`, `autonomy_level`, `default_proceeds_handling`, `disposal_authority_rules` (G-E4-10) |
| Đợt 0 — `AC Asset Service Hold` nhiều nguồn | BR-14-26, BR-14-30 | **Có** (`services/asset_hold.py`); thiếu nhãn nguồn `Asset Decommission` |
| Đợt 0 — role `Disposal Manager/User`, `Radiation Safety Officer`, `Asset Accountant` | §P1-E4.2 | **Có** (`fixtures/role.json`, `role_profile_catalog.py`) |
| Đợt 0 — loại sự kiện `Disposal Decided` | BR-14-29 | Kiểm tra lại `asset_lifecycle_event.json` khi code |
| E5 — `IMM Legal Parameter` | §P1-E4.3e | **Có** (fixture có `REPAIR_COST_RATIO_ALERT_PCT`) |
| E5 — adapter Journal Entry (COO §11.2) + `IMM Accounting Mapping` | BR-14-34 | Đợt 3. Nếu chưa có khi code E4: chuyển Written Off vẫn chạy, bỏ qua bút toán, ghi cảnh báo |
| E5 — `IMM Report Template` (COO §11.3) + quy ước Print Format (PLAN §1.3.6) | PF-E4-01/02 | Chưa có. Chốt quy ước một lần cho E3/E4/E5/E7/E8 |
| E6b — `ownership`, `assert_disposable`, `is_owner_return` | BR-14-28 | Đang code (phiên E6b sửa `imm14.py:76,137`) — E4 phải giữ hai lời gọi này |
| E8 — `open_recall`, `IMM Recall Asset Action` | BR-14-40 | Đang code |
| IMM-08 / IMM-11 / E2 — lịch PM, hiệu chuẩn, kiểm định | BR-14-27 vô hiệu lịch tương lai | Cần hàm "huỷ lịch tương lai của tài sản" ở từng service |
| IMM-13 — `Asset Transfer` External | BR-14-11 Điều chuyển | Có DocType `Asset Transfer` |

## P1-E4.10 ADR

### ADR-IMM14-E4-01: Một Workflow duy nhất có điều kiện, không hai Workflow
- **Status**: Accepted (đã chốt theo đề xuất, user duyệt 15/12/2026)
- **Date**: 2026-12-15
- **Context**: Frappe chỉ cho một Workflow active trên một DocType. E4 có hai quy trình (tài sản công, rút gọn) và hai nhánh tuỳ chọn (cấp trên quyết định, bức xạ).
- **Decision**: Một Workflow `IMM-14 Asset Decommission` chứa mọi trạng thái; transition dùng `condition` trên `doc.procedure_type`, `doc.authority_level`, `doc.is_radiation_device`, `doc.decision_outcome`. Service `imm14` kiểm tra lại cùng điều kiện (không tin riêng workflow).
- **Alternatives**: Hai DocType riêng — loại vì gãy cổng `assert_decommission_gate` và API đọc. Đổi Workflow theo hồ sơ bệnh viện — loại vì hồ sơ đang chạy sẽ đổi luồng giữa chừng.
- **Consequences**: `procedure_type` phải chụp lúc tạo (BR-14-09). Test phải phủ ma trận 2 thủ tục × 2 (bức xạ) × 2 (cấp trên).

### ADR-IMM14-E4-02: Tài sản chỉ `Decommissioned` ở `Completed`; khoá "Chờ xử lý" từ lúc có quyết định
- **Status**: Accepted (đã chốt theo đề xuất, user duyệt 15/12/2026)
- **Date**: 2026-12-15
- **Context**: COO §5.4.8 gắn Decommissioned với Completed; `Decommissioned` là trạng thái cuối, không có cạnh ra (`imm00.py:66`), nên mọi huỷ sau đó không hoàn được. Giữa quyết định và hoàn tất có thể hơn 60 ngày.
- **Decision**: Từ `Decided` (Chấp thuận) đặt khoá nguồn `Asset Decommission` (Out of Service, lý do "Chờ xử lý"); `Completed` mới gọi `transition_asset_status → Decommissioned`. Huỷ chỉ cho phép trước `Radiation Clearance`/`Executed` và chỉ gỡ khoá, không phải đảo `Decommissioned`.
- **Alternatives**: Decommissioned ngay ở Decided (như MVP vòng 2) — loại vì huỷ phải mở cạnh ra khỏi trạng thái cuối. Decommissioned ở Executed — để OQ-E4-07.
- **Consequences**: Cổng đổi điều kiện từ `docstatus = 1` sang `workflow_state = Completed` (BR-14-28). Hồ sơ MVP vòng 2 đã docstatus 1 (`Approved`) được patch sang `Completed` (G-E4-02).

### ADR-IMM14-E4-03: Hồ sơ theo từng thiết bị, gom bằng `dossier_no`
- **Status**: Accepted (đã chốt theo đề xuất, user duyệt 15/12/2026)
- **Date**: 2026-12-15
- **Context**: Một văn bản đề nghị 01/TSC-XLTS và một quyết định thường gồm nhiều thiết bị. Cổng, sự kiện vòng đời, khoá đều theo từng tài sản.
- **Decision**: Giữ một `Asset Decommission` cho một tài sản. Thêm `dossier_no` để gom; API thao tác hàng loạt (`bulk_transition_decommissions`) chuyển cùng lúc mọi hồ sơ cùng `dossier_no` và cùng trạng thái, chép `decision_*`, `dossier_complete_date` cho tất cả; mẫu 01 in theo `dossier_no`.
- **Alternatives**: DocType cha `IMM Disposal Dossier` có bảng thiết bị — sạch hơn về pháp lý nhưng thêm một DocType, một workflow và đổi cổng (OQ-E4-01).
- **Consequences**: Mỗi thiết bị trong hồ sơ gom có thể dừng riêng (ví dụ một máy bị trả lại). Báo cáo đếm theo thiết bị.

### ADR-IMM14-E4-04: `disposal_type` thay `disposal_method`, chuyển dữ liệu bằng patch
- **Status**: Accepted (đã chốt theo đề xuất, user duyệt 15/12/2026)
- **Date**: 2026-12-15
- **Context**: `disposal_method` (`Huỷ`, `Điều chuyển/Donation`, `Bán/Trade-in`, `Lưu trữ`) trộn hình thức pháp lý; API `list/get_decommission` và FE đang đọc nó. CSDL gần như trống (COO §0).
- **Decision**: Thêm `disposal_type`; patch ánh xạ `Huỷ → Thanh lý` + `liquidation_form = Phá dỡ, hủy bỏ`; `Điều chuyển/Donation → Điều chuyển`; `Bán/Trade-in → Bán`; `Lưu trữ` → giữ nguyên hồ sơ, ghi chú "cần rà soát" (không đoán). Bỏ `disposal_method` khỏi JSON ở bản sau; API trả thêm `disposal_type`, giữ khoá `disposal_method` = `disposal_type` một bản phát hành.
- **Alternatives**: Đổi options tại chỗ — loại vì mất lịch sử giá trị cũ trong audit.
- **Consequences**: FE đổi nhãn cột; test hợp đồng API thêm khoá mới.

## P1-E4.11 Gap so với code (`feat/p1-foundation` @ d02b2eb, đọc 15/12/2026)

| # | Hiện trạng | Evidence | Việc phải làm |
|---|---|---|---|
| G-E4-01 | `workflow_state` là Select 3 giá trị, **không có Workflow fixture** | `asset_decommission.json` (`workflow_state` Select `Draft/Approved/Cancelled`); `fixtures/workflow.json` không có IMM-14 | Đổi `workflow_state` sang Link `Workflow State`; tạo Workflow theo §P1-E4.5 (ADR-IMM14-E4-01); thêm state/action vào `workflow_state.json`, `workflow_action_master.json` |
| G-E4-02 | Submit = Approved = tài sản Decommissioned ngay | `services/imm14.py:187-237` | Chuyển việc đổi trạng thái tài sản sang `Completed` (ADR-IMM14-E4-02); patch hồ sơ cũ docstatus 1 → `workflow_state = Completed` |
| G-E4-03 | Cổng xét `docstatus = 1` | `services/imm14.py:56-87` | Đổi sang `workflow_state = Completed` (BR-14-28); giữ nhánh E6b |
| G-E4-04 | Cancel không hoàn trạng thái tài sản | `services/imm14.py:240-268` | BR-14-30: `Withdrawn` / cancel có lý do, gỡ khoá; chặn cancel từ Radiation Clearance trở đi |
| G-E4-05 | `disposal_method` trộn hình thức | `asset_decommission.json`; `_VALID_DISPOSAL_METHODS` trong `imm14.py` | ADR-IMM14-E4-04 |
| G-E4-06 | Chưa có trường giá trị, căn cứ, quyết định, hạn, tiền thu, bàn giao, khử nhiễm, phụ tùng, bức xạ | `asset_decommission.json` (12 trường) | Thêm theo §P1-E4.3b, 04 §P1-E4.1 |
| G-E4-07 | Yêu cầu xoá dữ liệu chỉ theo rủi ro High/Critical | `imm14.py:166-184` | Thêm điều kiện `stores_patient_data` (trường đã có trên `IMM Device Model`) — BR-14-24 |
| G-E4-08 | DocPerm dùng `Commissioning Manager/User`, `Compliance Manager` | `asset_decommission.json` permissions | Chuyển sang `Disposal Manager/User` + `Radiation Safety Officer` + `Asset Accountant` + Auditor (D3); giữ Super Admin |
| G-E4-09 | Không có `IMM Disposal Authority Rule`, `IMM Disposal Recovered Part` | thư mục `doctype/` | Tạo mới (bảng con) |
| G-E4-10 | Hồ sơ bệnh viện thiếu `governing_level`, `autonomy_level`, `default_proceeds_handling`, `disposal_authority_rules` | `imm_hospital_profile.json` | Thêm trường; cân nhắc tính `is_complete` có cần `disposal_authority_rules` khi công lập (OQ-E4-03) |
| G-E4-11 | `AC Asset` không có `has_radiation`; cờ bức xạ nằm ở model, nhóm tài sản, phiếu nghiệm thu | `imm_device_model.json`, `ac_asset_category.json`, `asset_commissioning.json` | Suy ra `is_radiation_device` (BR-14-21), không thêm trường lên tài sản |
| G-E4-12 | Nguồn khoá `Asset Decommission` chưa có nhãn | `services/asset_hold.py:41-49` | Thêm nhãn "Chờ xử lý tài sản (IMM-14)" |
| G-E4-13 | Chưa có print format nào trong app | PLAN §1.3.6 | PF-E4-01…03 |
| G-E4-14 | Không có job nhắc hạn / gợi ý | `hooks.py` scheduler | BR-14-37, BR-14-38 |
| G-E4-15 | Chưa có hàm huỷ lịch PM / hiệu chuẩn / kiểm định tương lai khi tài sản rời vận hành | `services/imm08.py`, `imm11.py`, `inspection.py` | BR-14-27 |
| G-E4-16 | FE: màn chi tiết duyệt một bước (`can_approve`) | `get_decommission` (`imm14.py:470`), 06 §13 | CTA theo transition được phép (06 §P1-E4) |
| G-E4-17 | `IMM Legal Parameter` thiếu 9 dòng E4 | `fixtures/imm_legal_parameter.json` | Thêm theo §P1-E4.3e |

## P1-E4.12 Điểm mở — đã chốt 15/12/2026

**Quyết định đã chốt 15/12/2026** — user duyệt "chốt theo đề xuất" cho toàn bộ bảng dưới (chuyển qua phiên điều phối P1). Cột cuối là phương án đã chốt; BR, ADR, gap và test trong module viết theo đó.

| Mã | Câu hỏi | Quyết định (chốt 15/12/2026 theo đề xuất BA) |
|---|---|---|
| OQ-E4-01 | Một quyết định thường gồm nhiều thiết bị: gom bằng `dossier_no` trên từng hồ sơ (ADR-IMM14-E4-03) hay tạo DocType cha `IMM Disposal Dossier`? | `dossier_no` + thao tác hàng loạt. Ít thay đổi, giữ cổng theo tài sản; xem lại khi E3 cần biên bản xử lý kiểm kê |
| OQ-E4-02 | Ánh xạ giá trị cũ `Huỷ`: Thanh lý (phá dỡ, hủy bỏ) hay Tiêu hủy? `Lưu trữ`: huỷ hồ sơ hay giữ? | `Huỷ → Thanh lý / Phá dỡ, hủy bỏ`; `Lưu trữ` giữ, đánh dấu "cần rà soát". CSDL gần như trống nên ảnh hưởng nhỏ |
| OQ-E4-03 | Không có dòng phân cấp khớp: chặn, hay mặc định `Thủ trưởng đơn vị`? Nhiều dòng khớp: lấy cấp nào? Có bắt buộc khai báo phân cấp mới coi hồ sơ bệnh viện công lập là hoàn chỉnh? | Chặn và nêu thiếu gì; nhiều dòng → cấp cao nhất; **có** bắt buộc với bệnh viện công lập |
| OQ-E4-04 | Ngưỡng bán (Đ31) áp cho cả `disposal_type = Bán` tài sản còn dùng được (Đ23–27, Đ58) hay chỉ thanh lý? | Áp cả hai, cùng tham số; pháp chế xác nhận Đ58 có cùng ngưỡng không |
| OQ-E4-05 | Khoá thiết bị ("Chờ xử lý") từ bước nào: Decided (đề xuất), Committee Review, hay ngay khi khoa đề nghị? | Từ Decided (Chấp thuận). Trước đó thiết bị hỏng đã bị khoá bởi nguồn sửa chữa; thiết bị hết niên hạn còn dùng được vẫn dùng |
| OQ-E4-06 | Hội đồng và Giám đốc không có role: ghi kết luận và quyết định bằng `Disposal Manager` + file đính kèm, hay thêm Role Profile "Ban Giám đốc" ký trên hệ thống? | `Disposal Manager` + file đính kèm (quyết định ký giấy hoặc chữ ký số ngoài hệ thống). Thêm profile Giám đốc khi làm chữ ký số chung |
| OQ-E4-07 | Tài sản `Decommissioned` ở `Completed` (COO) hay sớm hơn ở `Executed` (thiết bị đã rời đi)? | Giữ COO: `Completed`; trong khoảng Executed → Completed tài sản ở `Out of Service` lý do "Chờ xử lý" |
| OQ-E4-08 | Quy trình rút gọn kết thúc ở `Written Off` (COO §11.5) hay thêm `Completed` cho thống nhất? | Thêm `Completed` (cùng trạng thái cuối, cùng cổng) |
| OQ-E4-09 | `estimated_repair_cost` lấy từ đâu: nhập tay, hay gợi ý từ báo giá `Asset Repair` gần nhất? | Nhập tay, hiện gợi ý tổng chi phí sửa 12 tháng (E5 `REPAIR_COST_ALERT_WINDOW_MONTHS`) và báo giá gần nhất nếu có |
| OQ-E4-10 | Phụ tùng thu hồi nhập kho: tạo luôn `AC Spare Part` mới khi chưa có mã, hay bắt buộc chọn mã có sẵn? | Cho tạo mới (đánh dấu nguồn "thu hồi từ thanh lý") để kho không nhập tay lại |
| OQ-E4-11 | Hồ sơ của bệnh viện công lập bị huỷ sau quyết định chấp thuận: bắt buộc file văn bản thu hồi quyết định? | Bắt buộc `revocation_file` (BR-14-30b) |
| OQ-E4-12 | Có cần mẫu báo cáo định kỳ gửi cơ quan quản lý an toàn bức xạ (ngoài văn bản khai báo từng lần)? | Không trong E4; lưu file khai báo là đủ G8-06. Đưa vào P2 nếu có yêu cầu |
