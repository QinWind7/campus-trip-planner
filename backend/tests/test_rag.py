"""知识库加载、切片与检索降级测试（离线运行，不访问网络）。"""

from __future__ import annotations

from dataclasses import replace

from app.core.config import CITY_LIST, get_settings, resolve_city
from app.core.errors import CityNotSupportedError
from app.rag.loader import CityGuideLoader
from app.rag.service import RAGService
from app.rag.vector_store import LocalHybridStore, build_vector_store

REQUIRED_SECTIONS = ("城市概览", "平价景点", "平价美食", "交通", "避坑", "预算")


def test_all_eight_cities_loaded_with_six_sections() -> None:
    settings = get_settings()
    loader = CityGuideLoader(settings.city_data_dir)
    assert [city.name for city in loader.list_cities()] == ["合肥", "南京", "武汉", "杭州", "苏州", "郑州", "徐州", "洛阳"]
    assert len(CITY_LIST) == 8

    for city in CITY_LIST:
        info, chunks = loader.load_city(city.name)
        assert info.slug == city.slug
        assert info.source_doc == f"{city.slug}.md"
        assert chunks, f"{city.name} 没有切片"
        sections = {chunk.section for chunk in chunks}
        for keyword in REQUIRED_SECTIONS:
            assert any(keyword in section for section in sections), f"{city.source_doc} 缺少「{keyword}」章节"
        for chunk in chunks:
            assert chunk.city == city.name
            assert chunk.source_doc == city.source_doc
            assert chunk.section
            assert chunk.content.strip()
            assert len(chunk.content) <= 760 + 80  # 允许切片尾部标点溢出少量
            assert "<!--" not in chunk.content


def test_resolve_city_aliases_and_unknown_city() -> None:
    assert resolve_city("合肥").slug == "hefei"
    assert resolve_city("合肥市").slug == "hefei"
    assert resolve_city("Nanjing").slug == "nanjing"
    assert resolve_city(" 洛阳 ").slug == "luoyang"
    try:
        resolve_city("拉萨")
    except CityNotSupportedError as exc:
        message = str(exc)
        assert "暂不支持" in message and "拉萨" in message
        assert "合肥" in message and "洛阳" in message
        assert len(exc.supported) == 8
    else:  # pragma: no cover
        raise AssertionError("未知城市应抛出 CityNotSupportedError")


def test_local_hybrid_store_retrieves_relevant_sections() -> None:
    settings = get_settings()
    loader = CityGuideLoader(settings.city_data_dir)
    chunks = loader.load_all()
    store = LocalHybridStore(chunks)
    hits = store.search("hefei", "免费景点和学生美食", top_k=4)
    assert hits, "本地混合检索应返回结果"
    assert len(hits) <= 4
    assert all(hit.source_doc == "hefei.md" for hit in hits)
    assert all(hit.section and hit.content for hit in hits)
    assert hits == sorted(hits, key=lambda hit: -hit.score)
    joined_sections = " ".join(hit.section for hit in hits)
    assert "景点" in joined_sections or "美食" in joined_sections

    # 城市隔离：南京检索只返回 nanjing.md 的内容
    nanjing_hits = store.search("nanjing", "免费景点 美食 地铁", top_k=3)
    assert nanjing_hits and all(hit.source_doc == "nanjing.md" for hit in nanjing_hits)


def test_rag_service_falls_back_to_local_when_embedding_missing() -> None:
    settings = replace(get_settings(), embedding_api_key="", embedding_model="")
    loader = CityGuideLoader(settings.city_data_dir)
    store = build_vector_store(loader.load_all(), settings)
    assert isinstance(store, LocalHybridStore)
    assert store.mode == "local"

    service = RAGService(loader=loader, settings=settings, store=store)
    hits = service.search_city_guide("合肥", "合肥免费景点和学生美食", top_k=4)
    assert len(hits) == 4
    assert {"content", "source_doc", "section", "score"} <= set(hits[0])
    assert all(hit["source_doc"] == "hefei.md" for hit in hits)
    assert any("景点" in hit["section"] for hit in hits)
    assert any("美食" in hit["section"] for hit in hits)

    sections = service.sections_for_city("合肥")
    assert len(sections) >= 6
