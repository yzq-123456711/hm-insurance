from decimal import Decimal
from unicodedata import normalize
from langchain.tools import tool
from fastapi.encoders import jsonable_encoder
from langchain_core.messages import ToolMessage
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from app.modules.insurance_plan.schemas import InsurancePlanCreate
from app.agents.schemas import  InsuranceAgentContext
from app.infra.database import AsyncSessionFactory
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.product.models import Product
from app.modules.product.service import ProductService
from app.core.logging import get_logger

logger = get_logger(__name__)

def normalize_product_name(name: str) -> str:
    return "".join(normalize("NFKC", name).casefold().split())


def match_product_name(products: list[Product], product_name: str) -> list[Product]:
    name = normalize_product_name(product_name)
    if not name:
        return []

    exact_matches = [
        product for product in products if normalize_product_name(product.name) == name
    ]
    if exact_matches:
        return exact_matches

    return [
        product
        for product in products
        if name in normalize_product_name(product.name)
        or normalize_product_name(product.name) in name
    ]



@tool
async def save_insurance_plan(
    plan: InsurancePlanCreate,
    runtime: ToolRuntime[InsuranceAgentContext],
) -> dict[str, str]:
    """
    保存当前用户的保险推荐方案。
    当你查询完候选产品后，根据用户画像、候选产品生成保险组合方案，保存到数据库
    """

    async with AsyncSessionFactory() as session:
        service = InsurancePlanService(session)
        plan_id = await service.create_plan(
            user_id=runtime.context.user_id,
            data=plan,
        )

    return {
        "plan_id": str(plan_id),
        "message": "保险方案保存成功",
    }
@tool
async def query_candidate_products(
        categories: list[str],
        premium_min: Decimal | None = None,
        limit_per_category: int = 5
):
    """
    根据险种和保费条件查询可用于推荐的候选保险产品。当用户咨询具体保险产品或需要保险产品推荐时使用。

    Args:
        categories: 产品分类列表，可选值为 medical、critical_illness、life、accident。
        premium_min: 最低保费上限，可选参数，只返回最低保费小于该值的产品。
        limit_per_category: 每个险种最多返回的产品数量，可选参数，默认5。
    """

    async with AsyncSessionFactory() as session:
        #初始化service
        service = ProductService(session)
        #调用service，得到候选产品
        products: list[Product]= await service.list_candidates(
            categories,
            premium_min,
            limit_per_category
        )
        return jsonable_encoder(products)


@tool
async def query_product_clause(
        query: str,
        runtime: ToolRuntime,
        k: int = 5,
        product_id: int | None = None,
        product_name: str | None = None,
) -> str | Command:
    """查询指定保险产品的条款内容。

    Args:
        query: 需要从保险条款中查询的问题。
        k: 返回的条款片段数量。
        product_id: 用户明确提供的内部产品ID。用户只给了产品名时留空。
        product_name: 用户明确给出的产品名，保留版本。可从当前会话取得。
    """
    if runtime.state.get("pending_product_ids") is not None:
        return "请等待用户确认具体商品名称或版本后，再查询条款。"

    confirmed_id = runtime.state.get("confirmed_product_id")
    if confirmed_id is None and not (product_name or "").strip() and product_id is None:
        return "请提供产品名称或产品ID，以便查询条款。"

    async with AsyncSessionFactory() as session:
        products = await ProductService(session).list_products()

    if confirmed_id is not None:
        matches = [product for product in products if product.id == confirmed_id]
    elif product_name and product_name.strip():
        matches = match_product_name(products, product_name)
    else:
        matches = [product for product in products if product.id == product_id]

    if not matches:
        logger.info("条款查询未匹配到产品", product_name=product_name, supplied_id=product_id)
        return "商品库中没有匹配到该产品。请确认产品全名或版本。"
    if len(matches) > 1:
        names = "、".join(product.name for product in matches)
        return Command(update={
            "pending_product_ids": [product.id for product in matches],
            "messages": [ToolMessage(
                content=f"匹配到多个产品：{names}。请用户确认具体是哪一个产品或版本。",
                tool_call_id=runtime.tool_call_id,
            )],
        })

    product = matches[0]
    from app.rag import retriever

    chunks = await retriever.retrieve(query, k, product.id)
    logger.info(
        "条款查询完成",
        product_id=product.id,
        product_name=product.name,
        supplied_id=product_id,
        sections=[chunk.section_path for chunk in chunks],
    )
    if not chunks:
        return f"已确认产品「{product.name}」，但没有检索到与问题相关的条款。"

    clauses = "\n\n".join(
        f"章节：{' > '.join(chunk.section_path)}\n"
        f"内容：{chunk.content}"
        for chunk in chunks
    )
    return f"已确认产品：{product.name}\n\n{clauses}"
