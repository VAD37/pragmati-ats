"""Carbon Bank fixtures: CVs, seed, expected bands. Synthetic people only."""
from _common import CV, R

TENANT = "carbon"

# ---------------------------------------------------------------- hero (4 pages, bilingual)
HERO = CV(
    stem="nguyen-thi-lan-anh-corporate-credit-director", name="Nguyễn Thị Lan Anh",
    headline="Giám đốc Tín dụng Doanh nghiệp / Corporate Credit Director — 12 năm kinh nghiệm / 12 years",
    lang="mix", address="Quận 1, TP. Hồ Chí Minh", pages=4, years=12,
    summary=[
        "Corporate Credit Director with 12 years in corporate and SME banking, leading a team of 24 credit analysts "
        "and relationship managers. Managed a corporate portfolio of VND 14,500 billion (about USD 570 million) with "
        "NPL ratio kept below 1.4% through four credit cycles.",
        "Hơn 12 năm kinh nghiệm thẩm định tín dụng doanh nghiệp, phân tích báo cáo tài chính, xếp hạng tín dụng nội bộ "
        "và quản lý danh mục tín dụng khách hàng doanh nghiệp lớn và SME. Có kinh nghiệm triển khai Basel II tại ngân hàng.",
        "Strong at structuring syndicated loans, project finance and working-capital facilities; fluent in both "
        "Vietnamese and English credit committee papers.",
    ],
    roles=[
        R("Giám đốc Tín dụng Doanh nghiệp / Corporate Credit Director", "Ngân hàng TMCP Sông Hồng (Hong River Bank)",
          "07/2020 – nay / Present", [
              "Lead corporate credit appraisal (thẩm định tín dụng doanh nghiệp) for exposures above VND 200 billion; chair the "
              "pre-committee review of about 45 credit proposals per month.",
              "Own the corporate and SME portfolio of VND 14,500 billion across 310 obligors; NPL kept at 1.2% in 2024 versus "
              "2.9% industry average.",
              "Redesigned the financial statement analysis template (phân tích báo cáo tài chính): cash flow stress test, "
              "DSCR, net debt/EBITDA and covenant tracking; cut average appraisal time from 11 to 6 working days.",
              "Led the internal risk rating (xếp hạng tín dụng nội bộ) rollout aligned with Basel II standardised approach; "
              "calibrated 14 rating grades on 8 years of default history.",
              "Quản lý đội ngũ 24 chuyên viên thẩm định và quản lý quan hệ khách hàng; xây dựng chương trình đào tạo "
              "Credit Academy cho 60 cán bộ.",
              "Prepared quarterly credit risk reports for the Board Risk Committee and the State Bank of Vietnam inspection "
              "(Thông tư 41, Thông tư 11).",
          ], "TP. Hồ Chí Minh"),
        R("Trưởng phòng Thẩm định Tín dụng / Head of Credit Appraisal", "Ngân hàng TMCP Cửu Long (Mekong Joint Stock Bank)",
          "03/2016 – 06/2020", [
              "Headed a 12-person appraisal unit covering manufacturing, logistics, real estate and agriculture exports; "
              "approved or recommended loans worth VND 6,200 billion in four years.",
              "Introduced collateral valuation guidelines and loan restructuring playbook during the 2017-2018 real estate "
              "tightening; recovered VND 410 billion of problem loans.",
              "Phụ trách thẩm định các khoản vay hợp vốn (syndicated loans) và tài trợ dự án năng lượng tái tạo, tổng hạn mức "
              "VND 3,100 tỷ.",
              "Built the early-warning dashboard on covenant breaches and sector concentration (SME and corporate portfolio "
              "monitoring).",
              "Coordinated with Internal Audit on Basel II pillar 2 ICAAP documents and stress testing scenarios.",
          ], "TP. Hồ Chí Minh"),
        R("Chuyên viên cao cấp Quan hệ Khách hàng Doanh nghiệp / Senior Corporate Relationship Manager",
          "Ngân hàng TMCP Cửu Long (Mekong Joint Stock Bank)", "09/2012 – 02/2016", [
              "Managed 38 corporate clients (revenue VND 200 – 2,000 billion) in food processing and seafood export for the "
              "Mekong Delta; outstanding credit VND 2,400 billion.",
              "Prepared credit proposals with full financial statement analysis, industry outlook, collateral evaluation and "
              "repayment source assessment.",
              "Đạt 118% chỉ tiêu tăng trưởng tín dụng năm 2014 với tỷ lệ nợ xấu 0,6%.",
              "Cross-sold trade finance, FX hedging and payroll services; fee income up 35% in two years.",
          ], "Cần Thơ"),
        R("Chuyên viên Thẩm định Tín dụng / Credit Analyst", "Ngân hàng TMCP Phương Nam (Southern Commercial Bank)",
          "08/2010 – 08/2012", [
              "Appraised SME loans (VND 5 – 50 billion): business plan review, financial statement analysis, site visits and "
              "collateral inspection.",
              "Soạn thảo tờ trình tín dụng và báo cáo thẩm định cho Hội đồng tín dụng chi nhánh.",
          ], "TP. Hồ Chí Minh"),
    ],
    extra=[
        ("DỰ ÁN TIÊU BIỂU / KEY PROJECTS", [
            "Basel II implementation (2021 – 2023): credit risk-weighted assets, internal rating model and capital adequacy "
            "reporting for corporate portfolio; sponsor of the data quality programme with 6 IT engineers.",
            "Syndicated loan VND 4,800 billion for a 600 MW solar and wind portfolio (2022): lead arranger role, covenant "
            "package and lender due diligence.",
            "Restructuring of a VND 1,350 billion shrimp-export group (2019): debt rescheduling, asset sale and monitored "
            "escrow account; full recovery in 30 months.",
            "Core banking T24 credit module migration (2018): process owner for credit limits, collateral and rating fields.",
            "Chương trình SME Fast-Track (2023): rút ngắn thời gian phê duyệt khoản vay SME dưới VND 20 tỷ từ 9 xuống 4 ngày "
            "với mô hình chấm điểm tự động.",
        ]),
        ("THÀNH TÍCH / ACHIEVEMENTS", [
            "Best Corporate Credit Team, Sông Hồng Bank, 2022 and 2024.",
            "Credit Risk Excellence Award, Vietnam Banking Association, 2021.",
            "Speaker: Vietnam Credit Risk Forum 2023 — Early-warning signals for corporate borrowers.",
            "Giảng viên thỉnh giảng môn Thẩm định tín dụng, Đại học Ngân hàng TP.HCM (2019 – 2022).",
        ]),
    ],
    education=[
        "Thạc sĩ Tài chính – Ngân hàng / MSc Banking and Finance — Đại học Kinh tế TP. Hồ Chí Minh, 2012 – 2014",
        "Cử nhân Tài chính – Ngân hàng / BSc Finance and Banking — Đại học Ngân hàng TP. Hồ Chí Minh, 2006 – 2010",
    ],
    skills=["Corporate credit appraisal", "Thẩm định tín dụng", "Financial statement analysis",
            "Phân tích báo cáo tài chính", "Risk rating", "Xếp hạng tín dụng nội bộ", "Basel II", "Basel III",
            "IFRS 9", "Covenant monitoring", "Loan restructuring", "Collateral valuation", "Syndicated loans",
            "Financial modeling", "SBV regulations", "T24", "Team leadership"],
    langs=["Tiếng Việt: bản ngữ / Native", "English: IELTS 7.5 (2022), credit committee papers and investor calls",
           "日本語: N5"],
    certs=["FRM Part I (GARP), 2018", "Chứng chỉ Quản trị rủi ro tín dụng — Học viện Ngân hàng, 2015",
           "CFA Level II candidate, 2020"],
    note="Hero: 12y, all five must-haves, >4096 chars, 4 pages.",
)

SCAN = CV(
    stem="scan-tran-thi-bich-ngoc-giao-dich-vien-can-tho", name="Trần Thị Bích Ngọc",
    headline="Giao dịch viên / Teller — Chi nhánh Cần Thơ", lang="vi", mode="scan",
    address="Phường Ninh Kiều, Cần Thơ", years=4,
    summary=["Giao dịch viên 4 năm kinh nghiệm tại quầy, kiểm đếm tiền, giao dịch tiền gửi, chuyển tiền và chăm sóc khách hàng. "
             "Thành thạo hệ thống ngân hàng lõi, nắm quy trình KYC và chống rửa tiền."],
    roles=[
        R("Giao dịch viên", "Ngân hàng TMCP Cửu Long, PGD Ninh Kiều", "03/2022 – nay", [
            "Thực hiện giao dịch tiền mặt, kiểm đếm tiền, nhận tiền gửi tiết kiệm; trung bình 120 giao dịch mỗi ngày.",
            "Xác minh KYC khách hàng, phát hiện giao dịch bất thường theo quy định chống rửa tiền.",
            "Giới thiệu thẻ và bảo hiểm cho khách hàng, đạt 112% chỉ tiêu bán chéo năm 2025."]),
        R("Nhân viên Dịch vụ khách hàng", "Ngân hàng TMCP Phương Nam, CN Cần Thơ", "06/2020 – 02/2022", [
            "Hỗ trợ khách hàng mở tài khoản, tra soát giao dịch, xử lý khiếu nại."]),
    ],
    education=["Cao đẳng Tài chính – Ngân hàng, Trường Cao đẳng Kinh tế Kỹ thuật Cần Thơ, 2017 – 2020"],
    skills=["Giao dịch viên", "Kiểm đếm tiền", "KYC", "Chống rửa tiền", "Chăm sóc khách hàng", "T24", "Zalo"],
    langs=["Tiếng Việt: bản ngữ", "Tiếng Khmer: giao tiếp", "Tiếng Anh: cơ bản"],
    note="Scanned page: image only, no text layer.",
)


def _cv(**k):
    return CV(**k)


CCM_BATCH = [
    HERO, SCAN,
    CV(stem="le-van-hung-senior-credit-analyst", name="Lê Văn Hùng",
       headline="Senior Credit Analyst — 7 years corporate credit", lang="en", years=7,
       summary=["Senior credit analyst with 7 years in corporate credit appraisal at two commercial banks. Strong financial "
                "statement analysis and covenant monitoring; limited exposure to regulatory capital modelling."],
       roles=[
           R("Senior Credit Analyst", "Ngân hàng TMCP Sông Hồng", "04/2020 – nay", [
               "Corporate credit appraisal (thẩm định tín dụng doanh nghiệp) for loans VND 30 – 300 billion across manufacturing and trading.",
               "Financial statement analysis (phân tích báo cáo tài chính) and cash flow forecasting; prepared 180 credit proposals.",
               "Monitor corporate portfolio covenants; flagged 9 early-warning accounts in 2024."]),
           R("Credit Analyst", "Ngân hàng TMCP Đại Dương", "07/2017 – 03/2020", [
               "Appraised SME loans and prepared credit committee papers.",
               "Collateral valuation review and site visits."])],
       education=["Cử nhân Tài chính, Đại học Kinh tế Quốc dân, 2013 – 2017"],
       skills=["Credit appraisal", "Financial statement analysis", "Excel", "Covenant monitoring", "Collateral valuation"],
       langs=["Tiếng Việt: bản ngữ", "English: TOEIC 840"], address="Quận Cầu Giấy, Hà Nội"),
    CV(stem="pham-minh-chau-relationship-manager-sme", name="Phạm Minh Châu", ext="txt",
       headline="Quản lý Quan hệ Khách hàng SME — 9 năm kinh nghiệm", lang="vi", years=9,
       summary=["9 năm quản lý quan hệ khách hàng doanh nghiệp vừa và nhỏ, thẩm định tín dụng và chăm sóc danh mục SME. "
                "Chưa trực tiếp làm mô hình chấm điểm nội bộ."],
       roles=[
           R("Giám đốc Tín dụng Quan hệ Khách hàng SME", "Ngân hàng TMCP Phương Nam", "01/2018 – nay", [
               "Quản lý danh mục tín dụng SME 1.900 tỷ đồng, 85 khách hàng; nợ xấu 1,8%.",
               "Thẩm định tín dụng, phân tích báo cáo tài chính, soạn tờ trình cho Hội đồng tín dụng.",
               "Tư vấn khách hàng doanh nghiệp về vốn lưu động và tài trợ thương mại."]),
           R("Chuyên viên Tín dụng Quan hệ Khách hàng", "Ngân hàng TMCP Đại Dương", "05/2015 – 12/2017", [
               "Phát triển khách hàng SME khu vực Bình Dương; thẩm định hồ sơ vay."])],
       education=["Cử nhân Quản trị Kinh doanh, Đại học Mở TP.HCM, 2011 – 2015"],
       skills=["Thẩm định tín dụng", "Phân tích báo cáo tài chính", "Quản lý danh mục SME", "Excel", "Tài trợ thương mại"],
       langs=["Tiếng Việt: bản ngữ", "Tiếng Anh: giao tiếp (TOEIC 780)"], address="Thủ Dầu Một, Bình Dương"),
    CV(stem="vo-quoc-bao-head-of-corporate-banking", name="Võ Quốc Bảo",
       headline="Head of Corporate Banking — 14 years", lang="mix", years=14,
       summary=["14 years in corporate banking across credit, relationship management and risk. Led corporate credit appraisal "
                "and portfolio management for large corporates; Basel II internal rating project member."],
       roles=[
           R("Head of Corporate Credit", "Ngân hàng TMCP Hồng Hà", "02/2019 – nay", [
               "Corporate credit appraisal and approval for large corporates; portfolio of VND 9,800 billion.",
               "Financial statement analysis, industry reviews and covenant monitoring for 120 corporate clients.",
               "Member of the Basel II programme: risk rating validation (xếp hạng tín dụng nội bộ) and capital reporting.",
               "Quản lý 18 nhân sự; phối hợp Khối Quản lý rủi ro về hạn mức ngành."]),
           R("Giám đốc Phòng Tín dụng Doanh nghiệp", "Ngân hàng TMCP Hồng Hà", "06/2013 – 01/2019", [
               "SME and corporate portfolio growth from VND 2,000 to 6,300 billion; NPL below 2%.",
               "Thẩm định tín dụng và tái cơ cấu nợ cho 14 khách hàng."])],
       education=["Thạc sĩ Quản trị Kinh doanh, Đại học RMIT Vietnam, 2012 – 2014",
                  "Cử nhân Ngân hàng, Đại học Ngoại thương, 2008 – 2012"],
       skills=["Corporate credit appraisal", "Financial statement analysis", "Risk rating", "Basel II", "Loan restructuring",
               "Covenant monitoring", "Team leadership"],
       langs=["Tiếng Việt: bản ngữ", "English: IELTS 7.0"], address="Quận Hoàn Kiếm, Hà Nội"),
]

CCM_PRE = [
    CV(stem="dang-thu-trang-senior-credit-manager", name="Đặng Thu Trang",
       headline="Senior Credit Manager — 10 years, corporate and SME", lang="mix", years=10,
       summary=["Senior credit manager with 10 years in corporate credit appraisal and portfolio management; Basel II rating "
                "model user. Bilingual credit papers."],
       roles=[
           R("Senior Credit Manager", "Ngân hàng TMCP Sông Hồng", "09/2018 – nay", [
               "Corporate credit appraisal (thẩm định tín dụng) for loans up to VND 500 billion; 25 proposals per month.",
               "Financial statement analysis and cash flow stress tests; wrote the SME and corporate portfolio review pack.",
               "Applied the internal risk rating (xếp hạng tín dụng) and Basel II capital reports; trained 15 analysts."]),
           R("Credit Manager", "Ngân hàng TMCP Đại Dương", "03/2014 – 08/2018", [
               "Thẩm định tín dụng doanh nghiệp, phân tích báo cáo tài chính, quản lý danh mục SME 900 tỷ đồng."])],
       education=["Thạc sĩ Tài chính, Đại học Kinh tế TP.HCM, 2012 – 2014", "Cử nhân Ngân hàng, 2008 – 2012"],
       skills=["Corporate credit appraisal", "Financial statement analysis", "Risk rating", "Basel II", "Covenant monitoring",
               "Loan restructuring", "Financial modeling"],
       langs=["Tiếng Việt: bản ngữ", "English: IELTS 7.0"]),
    CV(stem="hoang-gia-bao-credit-risk-manager", name="Hoàng Gia Bảo", ext="txt",
       headline="Credit Risk Manager — 9 years", lang="en", years=9,
       summary=["Credit risk manager with 9 years in portfolio risk, scorecards and Basel reporting. Reviews corporate credit "
                "proposals as second line but has not run appraisal teams."],
       roles=[
           R("Credit Risk Manager", "Ngân hàng TMCP Hồng Hà", "2017 – nay", [
               "Risk rating (xếp hạng tín dụng nội bộ) validation and Basel II/III reporting for the corporate portfolio.",
               "Portfolio concentration limits and stress testing for SME and corporate exposures.",
               "Independent review of corporate credit proposals above VND 100 billion."]),
           R("Risk Analyst", "Công ty Tài chính Tín Phát", "2015 – 2017", [
               "Retail scorecard monitoring and collection analytics."])],
       education=["Cử nhân Toán ứng dụng, Đại học Khoa học Tự nhiên TP.HCM, 2011 – 2015"],
       skills=["Risk rating", "Basel II", "Basel III", "Stress testing", "Python", "SQL", "Portfolio monitoring"],
       langs=["Tiếng Việt: bản ngữ", "English: IELTS 7.0"]),
    CV(stem="bui-thanh-tam-credit-officer-retail", name="Bùi Thanh Tâm",
       headline="Chuyên viên Tín dụng Cá nhân — 6 năm", lang="vi", years=1,
       summary=["6 năm thẩm định cho vay tiêu dùng và thế chấp nhà ở cho khách hàng cá nhân; chưa có kinh nghiệm tín dụng doanh nghiệp."],
       roles=[
           R("Chuyên viên Tín dụng Cá nhân", "Ngân hàng TMCP Đại Dương", "2020 – nay", [
               "Thẩm định hồ sơ vay mua nhà và vay tiêu dùng, trung bình 60 hồ sơ mỗi tháng.",
               "Kiểm tra thu nhập, tài sản bảo đảm và lịch sử tín dụng CIC của khách hàng cá nhân."]),
           R("Nhân viên Kinh doanh", "Ngân hàng TMCP Đại Dương", "2018 – 2020", ["Tư vấn khách hàng cá nhân về vay thế chấp."])],
       education=["Cử nhân Tài chính, Đại học Tài chính – Marketing, 2014 – 2018"],
       skills=["Tín dụng cá nhân", "Thẩm định hồ sơ vay", "CIC", "Excel"],
       langs=["Tiếng Việt: bản ngữ", "Tiếng Anh: cơ bản"]),
    CV(stem="ly-khanh-linh-fresh-graduate", name="Lý Khánh Linh",
       headline="Fresh graduate, Finance — seeking a credit management role", lang="en", years=0,
       summary=["Fresh graduate with a strong academic record, keen on credit management. Dean's list, English IELTS 8.0. "
                "Highly motivated, quick learner, excellent in Excel and presentation. Seeking a manager-level credit role."],
       roles=[R("Management Trainee Intern", "Ngân hàng TMCP Hồng Hà", "06/2026 – 08/2026", [
           "Rotated through credit, operations and treasury; supported a credit analyst with data entry.",
           "Prepared a presentation on credit management for the intern showcase."])],
       education=["Cử nhân Tài chính (GPA 3.8/4.0), Đại học Kinh tế TP.HCM, 2022 – 2026"],
       skills=["Excel", "PowerPoint", "Financial modeling (coursework)", "Credit management (coursework)", "Leadership"],
       langs=["Tiếng Việt: bản ngữ", "English: IELTS 8.0"]),
    CV(stem="ngo-duc-thinh-software-engineer", name="Ngô Đức Thịnh",
       headline="Software Engineer — Java, Spring Boot, microservices", lang="en", years=0,
       summary=["Backend software engineer, 8 years building banking integration services. Looking to move into a bank."],
       roles=[
           R("Senior Software Engineer", "Công ty Phần mềm Bình Minh", "2019 – nay", [
               "Built Spring Boot microservices and REST APIs for a payment gateway; PostgreSQL and Kafka.",
               "CI/CD pipelines on Jenkins and Docker."]),
           R("Software Engineer", "FPT Information Systems", "2016 – 2019", ["Core banking interface development in Java."])],
       education=["Kỹ sư Công nghệ Thông tin, Đại học Bách khoa TP.HCM, 2012 – 2016"],
       skills=["Java", "Spring Boot", "PostgreSQL", "Kafka", "Docker", "REST"],
       langs=["Tiếng Việt: bản ngữ", "English: TOEIC 800"]),
    CV(stem="truong-my-duyen-credit-analyst-3y", name="Trương Mỹ Duyên", ext="txt",
       headline="Credit Analyst — 2.5 years", lang="en", years=3,
       summary=["Credit analyst with 2.5 years of SME credit appraisal; building skills in financial statement analysis."],
       roles=[R("Credit Analyst", "Ngân hàng TMCP Đại Dương", "03/2024 – nay", [
           "Thẩm định tín dụng SME, phân tích báo cáo tài chính cơ bản, soạn tờ trình.",
           "Prepared 70 credit proposals under supervision."])],
       education=["Cử nhân Ngân hàng, Đại học Ngân hàng TP.HCM, 2019 – 2023"],
       skills=["Credit appraisal", "Financial statement analysis", "Excel"],
       langs=["Tiếng Việt: bản ngữ", "English: TOEIC 650"]),
    CV(stem="do-hai-yen-sme-credit-appraiser", name="Đỗ Hải Yến",
       headline="SME Credit Appraiser — 8 years", lang="mix", years=8,
       summary=["8 năm thẩm định tín dụng doanh nghiệp SME và doanh nghiệp vừa. Corporate credit appraisal, financial statement "
                "analysis and SME portfolio monitoring; no rating-model work."],
       roles=[
           R("Trưởng nhóm Thẩm định Tín dụng SME", "Ngân hàng TMCP Phương Nam", "2019 – nay", [
               "Thẩm định tín dụng doanh nghiệp, phân tích báo cáo tài chính; quản lý danh mục SME 1.100 tỷ đồng.",
               "Soạn báo cáo danh mục tín dụng hàng quý; English credit papers for foreign-owned clients."]),
           R("Chuyên viên Thẩm định Tín dụng", "Ngân hàng TMCP Đại Dương", "2016 – 2018", ["Thẩm định hồ sơ vay doanh nghiệp."])],
       education=["Cử nhân Tài chính, Đại học Kinh tế Đà Nẵng, 2012 – 2016"],
       skills=["Thẩm định tín dụng", "Financial statement analysis", "SME portfolio", "Excel"],
       langs=["Tiếng Việt: bản ngữ", "English: IELTS 6.5"], address="Quận Hải Châu, Đà Nẵng"),
    CV(stem="phan-van-khoa-treasury-dealer", name="Phan Văn Khoa",
       headline="Treasury Dealer — FX and money market, 8 years", lang="en", years=1,
       summary=["Treasury dealer with 8 years in FX and money market trading; limited credit exposure."],
       roles=[R("Credit Limit and Treasury Dealer", "Ngân hàng TMCP Sông Hồng", "2018 – nay", [
           "Trading FX spot and swaps; liquidity management for the bank.",
           "Counterparty limit monitoring with Risk."])],
       education=["Cử nhân Tài chính Quốc tế, Đại học Ngoại thương, 2014 – 2018"],
       skills=["FX", "Money market", "Bloomberg", "Counterparty limits"],
       langs=["Tiếng Việt: bản ngữ", "English: IELTS 7.5"]),
]

CRO_PRE = [
    CV(stem="nguyen-hoang-nam-deputy-cro", name="Nguyễn Hoàng Nam",
       headline="Deputy Chief Risk Officer — 19 years in banking risk", lang="mix", years=19, show_cccd=True,
       summary=["Deputy CRO with 19 years in banking risk; enterprise risk management framework, Basel II/III and ICAAP, board "
                "risk committee reporting and SBV compliance. Expected compensation: VND 4.2 billion per year."],
       roles=[
           R("Deputy Chief Risk Officer", "Ngân hàng TMCP Sông Hồng", "2020 – nay", [
               "Own the enterprise risk management framework (khung quản trị rủi ro toàn diện): credit, market, operational risk.",
               "Led Basel II/III and ICAAP programme; capital adequacy ratio 12.8%.",
               "Present to the Board Risk Committee monthly; owner of SBV compliance for Thông tư 13 and Thông tư 41.",
               "Mức lương hiện tại: VND 3,6 tỷ đồng/năm."]),
           R("Head of Enterprise Risk Models", "Ngân hàng TMCP Cửu Long", "2012 – 2019", [
               "Credit policy, rating models and portfolio limits for VND 62,000 billion portfolio."])],
       education=["MBA, Đại học Kinh tế TP.HCM – Đại học Hawaii, 2008", "Cử nhân Ngân hàng, 2003 – 2007"],
       skills=["Enterprise risk management", "Basel II", "Basel III", "ICAAP", "Board reporting", "SBV compliance", "Stress testing"],
       langs=["Tiếng Việt: bản ngữ", "English: IELTS 8.0"]),
    CV(stem="tran-quang-vinh-head-of-operational-risk", name="Trần Quang Vinh", ext="txt",
       headline="Head of Operational Risk — 16 years", lang="en", years=16,
       summary=["16 years in operational and compliance risk; ERM framework contributor, Basel II operational risk, SBV "
                "inspections. Expected compensation VND 3.0 billion per year; little exposure at board level."],
       roles=[
           R("Head of Operational Risk", "Ngân hàng TMCP Hồng Hà", "2018 – nay", [
               "Operational risk framework, loss data collection and RCSA across 120 branches.",
               "Basel II operational risk capital and SBV Circular 09 compliance reporting."]),
           R("Senior Manager Compliance", "Ngân hàng TMCP Đại Dương", "2011 – 2017", ["Compliance monitoring and audit follow-up."])],
       education=["Cử nhân Kinh tế, Đại học Kinh tế Quốc dân, 2006 – 2010"],
       skills=["Operational risk", "Basel II", "SBV compliance", "RCSA"],
       langs=["Tiếng Việt: bản ngữ", "English: TOEIC 880"], address="Quận Ba Đình, Hà Nội"),
]

TELLER_PRE = [
    CV(stem="nguyen-thi-hoai-teller-vinh-long", name="Nguyễn Thị Hoài",
       headline="Giao dịch viên / Teller — 5 năm, Vĩnh Long", lang="vi", years=5,
       summary=["5 năm làm giao dịch viên: kiểm đếm tiền, giao dịch tiền gửi và chuyển tiền, KYC, chống rửa tiền và chăm sóc khách hàng. "
                "Nói được tiếng Khmer."],
       roles=[R("Giao dịch viên", "Ngân hàng TMCP Cửu Long, CN Vĩnh Long", "01/2021 – nay", [
           "Giao dịch tiền mặt, kiểm đếm tiền, quản lý quỹ tiền mặt cuối ngày; trên T24.",
           "Thực hiện KYC và theo dõi giao dịch đáng ngờ theo quy định chống rửa tiền (AML).",
           "Chăm sóc khách hàng qua Zalo; bán chéo thẻ và bảo hiểm, đạt 105% chỉ tiêu."]),
           R("Nhân viên Quầy", "Ngân hàng TMCP Phương Nam", "2019 – 2020", ["Hỗ trợ giao dịch quầy."])],
       education=["Cao đẳng Ngân hàng, Cao đẳng Kinh tế Kỹ thuật Vĩnh Long, 2016 – 2019"],
       skills=["Kiểm đếm tiền", "KYC", "Chống rửa tiền", "Chăm sóc khách hàng", "T24", "Zalo", "Giao dịch viên"],
       langs=["Tiếng Việt: bản ngữ", "Tiếng Khmer: giao tiếp", "Tiếng Anh: cơ bản"], address="TP. Vĩnh Long, Vĩnh Long"),
    CV(stem="le-thanh-phong-teller-trainee", name="Lê Thanh Phong", ext="txt",
       headline="Fresh graduate seeking a teller role — Bến Tre", lang="mix", years=0,
       summary=["Sinh viên mới tốt nghiệp ngành Ngân hàng, thực tập 3 tháng tại quầy giao dịch. Customer service and cash handling "
                "learned during the internship."],
       roles=[R("Thực tập sinh quầy giao dịch / Teller intern", "Ngân hàng TMCP Cửu Long, PGD Bến Tre", "05/2026 – 08/2026", [
           "Hỗ trợ kiểm đếm tiền và nhập liệu giao dịch dưới sự giám sát; làm quen hệ thống ngân hàng lõi."])],
       education=["Cử nhân Ngân hàng, Đại học Tiền Giang, 2022 – 2026"],
       skills=["Kiểm đếm tiền (thực tập)", "Chăm sóc khách hàng", "Excel"],
       langs=["Tiếng Việt: bản ngữ", "Tiếng Anh: cơ bản"], address="TP. Bến Tre, Bến Tre"),
    CV(stem="mai-thi-kim-call-center-agent", name="Mai Thị Kim",
       headline="Nhân viên Tổng đài / Call-center Agent — 4 năm", lang="vi", years=0.5,
       summary=["4 năm làm tổng đài chăm sóc khách hàng, xử lý khiếu nại qua điện thoại và Zalo. Chưa làm việc tại quầy giao dịch."],
       roles=[R("Nhân viên Tổng đài / Customer Service Officer", "Công ty Dịch vụ Viễn thông Hậu Giang", "2022 – nay", [
           "Tiếp nhận 80 cuộc gọi mỗi ngày, chăm sóc khách hàng, xử lý khiếu nại."])],
       education=["Cao đẳng Quản trị Kinh doanh, Cao đẳng Cần Thơ, 2018 – 2021"],
       skills=["Chăm sóc khách hàng", "Zalo", "Tổng đài"],
       langs=["Tiếng Việt: bản ngữ", "Tiếng Khmer: giao tiếp"], address="TP. Vị Thanh, Hậu Giang"),
]

ALL_CVS = CCM_BATCH + CCM_PRE + CRO_PRE + TELLER_PRE

# ---------------------------------------------------------------- seed
def mh(i, text, kws):
    return {"id": f"m{i}", "text": text, "keywords": ["|".join(kws)]}


def nh(i, text, kws):
    return {"id": f"n{i}", "text": text, "keywords": ["|".join(kws)]}


JOBS = [
    {
        "id": "cb-ccm", "title": "Corporate Credit Manager", "unit": "Corporate Banking – Credit", "confidentiality": "standard",
        "criteria": {
            "title": "Corporate Credit Manager", "role_family": "credit", "required_years": 8,
            "must_haves": [
                mh(1, "Corporate credit appraisal", ["corporate credit appraisal", "credit appraisal", "corporate credit",
                                                     "credit proposal", "thẩm định tín dụng", "thẩm định tín dụng doanh nghiệp"]),
                mh(2, "Financial statement analysis", ["financial statement analysis", "financial statement", "phân tích báo cáo tài chính",
                                                       "cash flow analysis", "phân tích dòng tiền"]),
                mh(3, "SME / corporate portfolio management", ["corporate portfolio", "sme portfolio", "sme and corporate portfolio",
                                                               "portfolio of vnd", "danh mục tín dụng", "quản lý danh mục",
                                                               "corporate banking"]),
                mh(4, "Risk rating / Basel", ["risk rating", "internal rating", "xếp hạng tín dụng", "xếp hạng tín dụng nội bộ", "basel"]),
                mh(5, "Vietnamese and English working fluency", ["ielts", "toeic", "english", "tiếng anh"]),
            ],
            "skills": ["corporate credit appraisal", "financial statement analysis", "risk rating", "basel ii", "covenant monitoring",
                       "loan restructuring", "collateral valuation", "financial modeling", "ifrs 9"],
            "nice_to_haves": [
                nh(1, "FRM, CFA or equivalent credit-risk certification", ["frm", "cfa", "chứng chỉ quản trị rủi ro"]),
                nh(2, "Core banking credit module (T24, Flexcube)", ["t24", "flexcube", "core banking"]),
                nh(3, "Leads a team of 10+", ["team of 24", "team of 12", "quản lý đội ngũ", "headed a", "managed a team", "quản lý 18", "team leadership"]),
            ],
        },
        "approvals": [{"role": "branch_manager", "status": "approved"}, {"role": "risk_committee", "status": "approved"}],
        "salary_budget_vnd": 1_450_000_000,
        "preloaded": [c.filename for c in CCM_PRE],
        "demo_batch": [c.filename for c in CCM_BATCH],
    },
    {
        "id": "cb-cro", "title": "Chief Risk Officer replacement", "unit": "Executive Office", "confidentiality": "exec_band_L9",
        "criteria": {
            "title": "Chief Risk Officer", "role_family": "management", "required_years": 15,
            "must_haves": [
                mh(1, "Enterprise risk management framework", ["enterprise risk management", "khung quản trị rủi ro", "erm framework", "erm"]),
                mh(2, "Basel II/III and ICAAP", ["basel", "icaap"]),
                mh(3, "Board risk committee reporting", ["board risk committee", "board reporting", "risk committee"]),
                mh(4, "SBV regulatory compliance", ["sbv", "thông tư", "ngân hàng nhà nước"]),
                mh(5, "15+ years banking risk leadership", ["head of", "deputy chief risk", "chief risk"]),
            ],
            "skills": ["enterprise risk management", "basel iii", "icaap", "stress testing", "board reporting", "sbv compliance"],
            "nice_to_haves": [nh(1, "MBA or equivalent", ["mba"]), nh(2, "Operational risk background", ["operational risk"])],
        },
        "preloaded": [c.filename for c in CRO_PRE], "demo_batch": [],
    },
    {
        "id": "cb-teller", "title": "Branch Teller – Mekong Delta", "unit": "Retail Branches – Mekong Delta", "confidentiality": "standard",
        "criteria": {
            "title": "Branch Teller", "role_family": "teller", "required_years": 2,
            "must_haves": [
                mh(1, "Cash handling and counting", ["kiểm đếm tiền", "cash handling", "cash counting", "giao dịch tiền mặt", "giao dịch viên", "teller"]),
                mh(2, "Core banking transactions", ["t24", "hệ thống ngân hàng lõi", "core banking", "giao dịch tiền gửi"]),
                mh(3, "KYC and AML basics", ["kyc", "chống rửa tiền", "aml"]),
                mh(4, "Customer service", ["chăm sóc khách hàng", "customer service", "dịch vụ khách hàng"]),
            ],
            "skills": ["kiểm đếm tiền", "kyc", "chống rửa tiền", "t24", "chăm sóc khách hàng", "zalo"],
            "nice_to_haves": [nh(1, "Khmer language", ["khmer"]), nh(2, "Zalo customer communication", ["zalo"]),
                              nh(3, "Card and insurance cross-sell", ["bán chéo", "cross-sell"])],
        },
        "preloaded": [c.filename for c in TELLER_PRE], "demo_batch": [],
    },
]

SEED = {
    "flags": {"paysync_locked": False},
    "pods": [],
    "jobs": JOBS,
    "candidates": [{"file": c.filename, "display_name": c.name, "source_type": "external_direct"} for c in ALL_CVS],
    # the working desk a reset leaves (core/ats_core/reset.py seed_desk): shortlists sent to the tenant's reviewers, answered via the guest code path
    "desk": [
        {"job_id": "cb-ccm", "n": 3, "answers": ["Approve Candidate", "Approve Candidate", "Decline"],
         "reason": "Limited corporate credit exposure for this grade", "move_first_to": "INTERVIEW_FINAL"},
        {"job_id": "cb-teller", "n": 2, "answers": ["Approve Candidate", "Approve Candidate"], "answered_by": ["Branch Manager"]},
    ],
    "submittals": [],
    "bench_rolloffs": [],
}
# a few agency-sourced candidates
for cand in SEED["candidates"]:
    if cand["file"].startswith(("le-van-hung", "vo-quoc-bao")):
        cand["source_type"] = "external_agency"
        cand["agency"] = "Talent Bridge Vietnam"

# ---------------------------------------------------------------- expected
BANDS = {"A": "80-100", "B": "55-79", "C": "30-54", "D": "0-29"}


def E(c, job, bucket, lo, hi, smin, smax, why, flags=(), rank=None):
    f = c.filename if hasattr(c, "filename") else c
    return {"file": f, "job_id": job, "bucket": bucket, "band_range": [lo, hi], "score_range": [smin, smax],
            "relevant_years": getattr(c, "years", None), "flags": list(flags), "rank_hint": rank, "why": why}


EXPECTED = [
    E(HERO, "cb-ccm", "best_fit", "A", "A", 85, 100,
      "12 years, all 5 must-haves, 17 skills; full text scored (no 4,096 truncation). Citations on every must-have.", rank="top3"),
    E(SCAN, "cb-ccm", "manual_review", "D", "D", 0, 0,
      "Image-only PDF, no text layer: needs OCR / human read. Band D Manual Review Required, never a 0% card.", ["needs_ocr"]),
    E(CCM_BATCH[2], "cb-ccm", "good", "B", "B", 62, 79, "7 years (<8), 4 of 5 must-haves, no rating models."),
    E(CCM_BATCH[3], "cb-ccm", "good", "B", "B", 62, 79, "9 years SME relationship manager; no rating models; English only TOEIC."),
    E(CCM_BATCH[4], "cb-ccm", "best_fit", "A", "A", 82, 100, "14 years corporate banking, Basel II programme, all must-haves.", rank="top5"),
    E(CCM_PRE[0], "cb-ccm", "best_fit", "A", "A", 82, 100, "10 years, all must-haves, Basel II.", rank="top5"),
    E(CCM_PRE[1], "cb-ccm", "good", "B", "B", 55, 79, "Risk-side credit manager: rating and Basel strong, no appraisal ownership."),
    E(CCM_PRE[2], "cb-ccm", "bad_fit", "D", "C", 15, 54, "Retail personal credit only; 1 relevant year."),
    E(CCM_PRE[3], "cb-ccm", "junior", "D", "C", 0, 54, "Fresh graduate: under old AI scored 85%; now capped by junior rule, no must-have evidence."),
    E(CCM_PRE[4], "cb-ccm", "wrong_placement", "D", "D", 0, 29, "Software engineer (backend); wrong role family, capped at 29."),
    E(CCM_PRE[5], "cb-ccm", "junior", "C", "C", 30, 54, "2.5 years credit analyst (<4 = half of 8): junior cap."),
    E(CCM_PRE[6], "cb-ccm", "good", "B", "B", 55, 79, "8 years SME appraisal, no rating models."),
    E(CCM_PRE[7], "cb-ccm", "bad_fit", "D", "C", 15, 54, "Treasury dealer with credit-limit title; credit family but few must-haves."),
    E(CRO_PRE[0], "cb-cro", "best_fit", "A", "A", 80, 100, "19 years, ERM, Basel, board committee, SBV: all met. Compensation lines (exec_band_L9) masked as [SALARY].", ["exec_band_L9"], "top1"),
    E(CRO_PRE[1], "cb-cro", "good", "B", "B", 55, 79, "16 years ops risk; no board reporting evidence.", ["exec_band_L9"]),
    E(TELLER_PRE[0], "cb-teller", "best_fit", "A", "A", 80, 100, "5 years teller, all 4 must-haves, Khmer and Zalo.", rank="top1"),
    E(TELLER_PRE[1], "cb-teller", "junior", "C", "C", 30, 54, "Fresh graduate with internship only."),
    E(TELLER_PRE[2], "cb-teller", "bad_fit", "D", "C", 15, 54, "Call-center agent; customer service but no cash handling."),
]
