from scripts import job_taxonomy as taxonomy


def test_keyword_match_short_tokens():
    """Short English tokens must use word-boundary matching."""
    # Should NOT match inside words
    assert not taxonomy.keyword_match("go", "good communication")
    assert not taxonomy.keyword_match("go", "ongoing growth")
    assert not taxonomy.keyword_match("go", "goal oriented")
    assert not taxonomy.keyword_match("ai", "the main issue")
    assert not taxonomy.keyword_match("ai", "email notification")
    assert not taxonomy.keyword_match("ui", "equipment maintenance")
    assert not taxonomy.keyword_match("qa", "Iraq withdrawal")
    assert not taxonomy.keyword_match("bi", "mobile application")
    assert not taxonomy.keyword_match("rag", "courageous decision")
    # Should match as standalone words
    assert taxonomy.keyword_match("go", "go backend developer")
    assert taxonomy.keyword_match("go", "精通Go语言开发")
    assert taxonomy.keyword_match("ai", "ai algorithm engineer")
    assert taxonomy.keyword_match("ui", "ui designer")
    assert taxonomy.keyword_match("qa", "qa engineer")
    assert taxonomy.keyword_match("bi", "bi analyst")
    assert taxonomy.keyword_match("rag", "rag pipeline")


def test_strong_negatives_not_tech():
    """Non-tech jobs must not be classified into tech categories."""
    tech_categories = {
        "ai_algorithm", "data_engineering", "frontend_client",
        "cloud_infra", "security", "testing_quality", "backend_engineering",
    }
    tech_roles = {
        "java-backend-engineer", "backend-engineer", "frontend-engineer",
        "ai-algorithm-engineer", "data-engineer", "cloud-sre-engineer",
        "security-engineer", "testing-engineer",
    }
    negatives = [
        ("口腔医生", "医疗健康", "负责口腔诊疗", "持有口腔执业医师资格证"),
        ("护士", "医疗护理", "负责病房护理工作", "持有护士执业证书"),
        ("小学教师", "教育培训", "负责小学数学教学", "持有教师资格证"),
        ("普工", "生产制造", "负责生产线操作", "初中学历以上"),
        ("电工", "建筑维修", "负责电气设备维护", "持有电工证"),
        ("厨师", "餐饮服务", "负责中餐烹饪", "持有厨师证"),
        ("会计", "财务会计", "负责公司账务处理", "持有会计从业资格证"),
        ("销售代表", "销售", "负责区域客户开发与维护", "大专以上学历"),
        ("客服专员", "客户服务", "负责客户咨询与投诉处理", "普通话标准"),
        ("保安", "安保服务", "负责园区安全巡逻", "身体健康"),
    ]
    for title, cat, resp, req in negatives:
        cat_result = taxonomy.classify_job(title, cat, resp, req, [])
        role_id, _ = taxonomy.infer_role(title, cat, "", [])
        assert cat_result not in tech_categories, f"{title} classified as {cat_result}"
        assert role_id not in tech_roles, f"{title} inferred as {role_id}"


def test_strong_positives_correct():
    """Tech jobs must be correctly classified."""
    positives = [
        ("Go 后端工程师", "技术研发", "backend_engineering", "backend-engineer"),
        ("Golang Developer", "Engineering", "backend_engineering", "backend-engineer"),
        ("Java 后端工程师", "技术研发", "backend_engineering", "java-backend-engineer"),
        ("前端 React 工程师", "技术研发", "frontend_client", "frontend-engineer"),
        ("算法工程师", "技术研发", "ai_algorithm", "ai-algorithm-engineer"),
        ("数据工程师", "技术研发", "data_engineering", "data-engineer"),
    ]
    for title, cat, expected_cat, expected_role in positives:
        cat_result = taxonomy.classify_job(title, cat, "", "", [])
        role_id, _ = taxonomy.infer_role(title, cat, "", [])
        assert cat_result == expected_cat, f"{title} classified as {cat_result}, expected {expected_cat}"
        assert role_id == expected_role, f"{title} role {role_id}, expected {expected_role}"


def test_extract_skills_and_evidence():
    text = "熟悉 Java Spring Boot、MySQL、Redis、Docker 和 K8s"
    skills = taxonomy.extract_skills(text)
    assert {"Java", "SQL", "Redis", "Docker", "Kubernetes"}.issubset(skills)
    assert all({"skill", "matched", "dimension"} <= set(item) for item in taxonomy.extract_skill_evidence(text))


def test_classification_role_and_capabilities():
    skills = ["Python", "Machine Learning", "Docker"]
    assert taxonomy.classify_job("大模型算法工程师", "", "", "", skills) == "ai_algorithm"
    assert taxonomy.infer_role("大模型算法工程师", "", "ai_algorithm", skills)[0] == "ai-algorithm-engineer"
    assert set(taxonomy.capability_dimensions(skills)) == {"工程基础能力", "智能技术能力", "基础设施能力"}
    assert round(sum(taxonomy.capability_scores(skills).values()), 1) == 100.0


def test_resume_fields_and_application_score():
    resume = taxonomy.parse_resume_text("5年 Java 和 MySQL 开发经验，本科学历")
    assert resume["years"] == 5
    assert resume["education"] == "本科"
    assert {"Java", "SQL"}.issubset(resume["skills"])
    job = {
        "normalized_skills": "Java|SQL",
        "work_years": "3年",
        "requirement": "本科，3年经验",
        "quality_score": 90,
    }
    result = taxonomy.score_application(job, resume)
    assert result["relative_ability_score"] >= 80
    assert result["missing_skills"] == []


def test_normalizers_and_serializers():
    assert taxonomy.slug(" Java / 后端 ") == "java-后端"
    assert taxonomy.extract_required_years("三年以上经验") == 3
    assert taxonomy.extract_education_level("Master degree") == "硕士"
    assert "Java" in taxonomy.skill_evidence_json("Spring Boot")
    assert taxonomy.capability_scores_json(["Java"]).startswith("{")
