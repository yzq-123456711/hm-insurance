import re
from unicodedata import normalize

from langchain_core.messages import AIMessage, BaseMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from app.agents.chitchat import init_chitchat_agent
from app.agents.schemas import InsuranceAgentState, Intent,InsuranceAgentContext
from .intent_router import intent_router
from app.agents.insurance_advisor import init_insurance_advisor
from app.agents.tools import match_product_name, normalize_product_name
from app.infra.database import AsyncSessionFactory
from app.modules.product.service import ProductService
from app.modules.product.models import Product


def needs_product_confirmation(message: str) -> bool:
    """识别用户明确表示无法确定自己是哪款保险的情况。"""
    text = normalize("NFKC", message)
    unsure = re.search(
        r"不确定|不清楚|不知道|分不清|没确认|可能|只记得|搞不清|记不清|拿不准|忘了|版\s*还是",
        text,
    )
    alternatives = re.search(
        r"还是|或者|或是|也可能|二选一|哪(?:个|款|一款|种|一版)|什么版本|版\s*(?:和|与|、).{1,12}版",
        text,
    )
    insurance = re.search(r"保单|投保|续保|保险|重疾|医疗险|意外险|寿险|条款", text)
    comparison = re.search(r"对比|比较|区别|分别|各自", text)
    return bool(unsure and alternatives and insurance and not comparison)


def product_confirmation_reply(
    message: str, products: list[Product], pending_ids: list[int],
) -> list[Product]:
    """只用用户的最新回复匹配待确认商品。"""
    text = normalize_product_name(message).strip("。!?，,")
    text = re.sub(r"^(?:我说的是|我买的是|我的是|确认是|是)", "", text)
    candidates = [p for p in products if not pending_ids or p.id in pending_ids]
    full_names = [p for p in candidates if normalize_product_name(p.name) == text]
    if full_names:
        return full_names

    if not pending_ids:
        return []
    return match_product_name(candidates, text)


def named_products(message: str, products: list[Product]) -> list[Product]:
    text = normalize_product_name(message)
    matches = [
        (product, normalize_product_name(product.name))
        for product in products
        if normalize_product_name(product.name) in text
    ]
    # 更长的完整名称在同一位置覆盖简称，不丢弃句中独立出现的产品。
    return [
        product for product, name in matches
        if any(
            not any(
                len(other) > len(name) and outer.start() <= hit.start() and hit.end() <= outer.end()
                for _, other in matches for outer in re.finditer(re.escape(other), text)
            )
            for hit in re.finditer(re.escape(name), text)
        )
    ]


def ask_product_confirmation(products: list[Product], previous_workflow: Intent) -> Command[Intent]:
    options = "、".join(product.name for product in products)
    prompt = f"请确认是哪款产品：{options}。" if options else "请先确认保单上的产品全名和版本（如果有）。"
    return Command(
        update={
            "messages": [AIMessage(prompt + "确认后我会继续回答原来的条款问题。")],
            "pending_product_ids": [product.id for product in products],
            "confirmed_product_id": None,
            "previous_workflow": previous_workflow,
            "active_workflow": "recommendation_plan",
        },
        goto=END,
    )


# 一、定义节点

# 1.路由节点
async def route_node(
    state: InsuranceAgentState,
) -> Command[Intent]:
    """意图识别节点，后续再完善"""
    # 1.获取active_workflow，也就是上一轮会话的工作流
    previous_workflow = state.get("active_workflow", "")
    message = state["messages"][-1].text
    pending_ids = state.get("pending_product_ids")
    if normalize_product_name(message).strip("。!?") in {"取消", "取消查询", "先不查了"}:
        if pending_ids is not None:
            return Command(
                update={
                    "messages": [AIMessage("已取消这次条款查询。")],
                    "pending_product_ids": None,
                    "confirmed_product_id": None,
                },
                goto=END,
            )
    needs_confirmation = needs_product_confirmation(message)
    if pending_ids is not None or needs_confirmation:
        async with AsyncSessionFactory() as session:
            products = await ProductService(session).list_products()
        if needs_confirmation:
            matches = named_products(message, products)
            return ask_product_confirmation(matches if len(matches) > 1 else [], previous_workflow)

        matches = product_confirmation_reply(message, products, pending_ids)
        if not matches and re.search(r"换个|换成|改问|另一个|另外|[？?]", message):
            # 允许用户在待确认时明确提出一个新的商品问题。
            matches = named_products(message, products)
        if len(matches) == 1:
            return Command(
                update={
                    "pending_product_ids": None,
                    "confirmed_product_id": matches[0].id,
                    "previous_workflow": previous_workflow,
                    "active_workflow": "recommendation_plan",
                },
                goto="recommendation_plan",
            )
        return ask_product_confirmation(
            [product for product in products if product.id in pending_ids], previous_workflow
        )

    # 2.获取上轮AI消息
    previous_ai_message = find_previous_ai_message(state['messages'])
    # 3.拼接上下文
    context = f"上轮对话工作流:{previous_workflow}\n上轮对话AI回复:{previous_ai_message}"
    # 4.意图识别
    result = await intent_router.route(message, context)

    # 4.1.返回str，说明是寒暄，直接返回固定回复，跳至END
    if isinstance(result, str):
        return Command(
            update={
                "messages": [AIMessage(content=result)],
                "confirmed_product_id": None,
                "previous_workflow": previous_workflow,
                "active_workflow": "chitchat",
            },
            goto=END,
        )

    confirmed_id = None
    if result.intent == "recommendation_plan":
        async with AsyncSessionFactory() as session:
            products = await ProductService(session).list_products()
        matches = named_products(message, products)
        if len(matches) == 1:
            confirmed_id = matches[0].id

    # 4.2.返回RouteResult，记录上轮工作流、本轮工作流
    return Command(
        update={
            "previous_workflow": previous_workflow,
            "confirmed_product_id": confirmed_id,
            "active_workflow": result.intent
        },
        goto=result.intent,
    )

def find_previous_ai_message(messages: list[BaseMessage]) -> str:
    """查找本轮用户消息之前最近一条可展示的AI回复"""

    for message in reversed(messages[:-1]):
        # 跳过非AIMessage
        if not isinstance(message, AIMessage):
            continue
        # 跳过工具消息
        if message.tool_calls:
            continue
        # 如果是正常AIMessage，直接返回
        if message.text:
            return message.text
    # 如果是空消息
    return ""

# 2.闲聊节点
async def chitchat_node(state: InsuranceAgentState) -> dict:
    return {"messages": [AIMessage("你好，今天想聊点什么？")]}


# 3.保险推荐节点
async def recommendation_node(state: InsuranceAgentState) -> dict:
    return {"messages": [AIMessage("保险推荐工作流暂未接入。")]}


# 4.理赔节点
async def claim_node(state: InsuranceAgentState) -> dict:
    return {"messages": [AIMessage("理赔工作流暂未接入。")]}


# 5.人工节点
def human_handoff_node(state: InsuranceAgentState) -> dict:
    return {"messages": [AIMessage("已记录转人工请求，后续可接入人工客服系统。")]}


# 6.fallback节点
def fallback_node(state: InsuranceAgentState) -> dict:
    return {"messages": [AIMessage("我还不能确定你的需求，请说明是想咨询保险、推荐方案还是办理理赔。")]}

# 二、定义主Graph
def init_insurance_orchestrator(
    checkpointer: AsyncPostgresSaver,
):
    """初始化保险顾问主Graph"""

    builder = StateGraph(InsuranceAgentState, checkpointer=InsuranceAgentContext )
    builder.add_node("route", route_node)
    builder.add_node("chitchat", init_chitchat_agent())
    builder.add_node("recommendation_plan", init_insurance_advisor())
    builder.add_node("human_handoff", human_handoff_node)
    builder.add_node("fallback", fallback_node)
    builder.add_node("claim", claim_node)

    builder.add_edge(START, "route")
    builder.add_edge("chitchat", END)
    builder.add_edge("recommendation_plan", END)
    builder.add_edge("claim", END)
    builder.add_edge("human_handoff", END)
    builder.add_edge("fallback", END)

    return builder.compile(checkpointer=checkpointer)
