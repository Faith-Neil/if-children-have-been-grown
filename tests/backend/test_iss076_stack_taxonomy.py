from icg.domain.technical_fact_prefill import registered_stack, stack_entailed, unregistered_version


def workflow_with_pages(text):
    return {"files": {"f": {"file_role": "tender", "pages": [{"text": text}]}}}


def test_stack_entailment_hypernyms_and_unregistered_children():
    wf = workflow_with_pages("要求支持 CentOS 7 与 AIX、IBM Power 小型机。")
    registered = registered_stack(wf)
    assert stack_entailed("Linux", registered)
    assert stack_entailed("Unix", registered)
    assert stack_entailed("小型机", registered)
    assert not stack_entailed("Ubuntu", registered)


def test_unregistered_version_detection():
    wf = workflow_with_pages("数据库为 Oracle 11g。")
    registered = registered_stack(wf)
    assert not unregistered_version("Oracle 11g", registered)
    assert unregistered_version("Oracle 19c", registered)
    assert not unregistered_version("Linux", registered)
