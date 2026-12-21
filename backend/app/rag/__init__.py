"""RAG 预留包。

下一步计划：
1. 将 data/cities/*.md 切分为带元数据的文档块；
2. 接入 Embedding 与向量库，提供 Retriever 接口；
3. 由 planner 基于检索结果生成带 source_doc 的行程。

MVP-0 仅保留包结构，不引入任何向量库依赖。
"""
