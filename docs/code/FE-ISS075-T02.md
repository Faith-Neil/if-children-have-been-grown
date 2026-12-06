# FE-ISS075-T02 代码说明

`kbUploadPlaceholder` 生成本地上传中占位行，`mergeKbUploads` 将占位行放在服务端文档之前。`KnowledgeBaseAdminPage` 在上传开始时插入占位并维护上传计数，成功或失败后按临时 document_id 精确移除，因此同一批次多个文件不会互相覆盖。上传中禁用分块、重解析、删除和启停操作，避免把尚未建档的临时行当真实 RAGFlow 文档操作。
