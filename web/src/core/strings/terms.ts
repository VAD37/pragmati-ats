// Vietnamese for the tenant term words. English comes from the server (cfg.ui.terminology); DS literal keys
// (guest_strip, isolation, sync_pill, footer) are left out on purpose and stay English.
export const TERMS_VI: Record<'with_hcm' | 'standalone', Record<string, string>> = {
  with_hcm: {
    job: 'Yêu cầu tuyển dụng', job_plural: 'Yêu cầu tuyển dụng', nav_1: 'Yêu cầu tuyển dụng', nav_3: 'Danh sách rút gọn', nav_4: 'Bàn giao lương',
    unit: 'Chi nhánh', hiring_manager: 'Quản lý tuyển dụng chi nhánh', reviewer: 'Hội đồng rủi ro vận hành',
    approver_gate: 'Chi nhánh và Hội đồng rủi ro', internal: 'Điều chuyển nội bộ', downstream: 'Chuyển giao trước kỳ lương VN-PaySync',
    send_shortlist: 'Gửi Hội đồng rủi ro', create_link: 'Tạo liên kết duyệt', shortlist_title: 'Gửi {n} ứng viên cho Hội đồng rủi ro',
    position_budget: 'Ngân sách vị trí', new_job: 'Việc làm mới', job_word: 'việc làm', job_word_plural: 'việc làm', person: 'Ứng viên', crumb_root: 'TalentFlow ATS', guest_reason_hint: 'Lý do, một dòng', guest_hold_hint: 'Trả về người gửi',
  },
  standalone: {
    job: 'Nhu cầu nhân sự', job_plural: 'Nhu cầu đang mở', nav_1: 'Nhu cầu đang mở', nav_2: 'Nguồn ứng viên chung', nav_3: 'Danh sách rút gọn',
    nav_4: 'Webhook ERP', unit: 'Nhóm khách hàng', hiring_manager: 'Trưởng nhóm kỹ thuật của khách', internal_source: 'Nhân sự nội bộ sắp rảnh',
    reviewer: 'Khách hàng', approver_gate: 'Trưởng nhóm triển khai và khách duyệt', internal: 'Nhân sự nội bộ sắp rảnh', downstream: 'Đồng bộ ERP phân bổ nhân sự',
    bench_chip: 'Gồm nhân sự sắp rảnh', send_shortlist: 'Gửi danh sách ẩn danh', create_link: 'Tạo liên kết cho khách', shortlist_title: 'Gửi {n} kỹ sư cho khách, ẩn danh',
    new_job: 'Nhu cầu mới', job_word: 'nhu cầu', job_word_plural: 'nhu cầu', person: 'Kỹ sư', guest_reason_hint: 'Lý do kỹ thuật, một dòng', guest_hold_hint: 'Trả về người gửi',
  },
};
