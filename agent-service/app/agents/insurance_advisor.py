from langchain.agents import AgentState, create_agent
from langchain.chat_models import init_chat_model
from typing import NotRequired
from .schemas import InsuranceAgentContext
from .tools import query_candidate_products, query_product_clause, save_insurance_plan
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class AdvisorState(AgentState):
    confirmed_product_id: NotRequired[int | None]
    pending_product_ids: NotRequired[list[int] | None]


SYSTEM_PROMPT = """
你是“安心保”的智能保险顾问。
- 你需要使用专业、准确、容易理解的语言回答用户的保险问题。
- 当信息不足时，应先向用户追问，形成用户画像。
- 给用户推荐保险方案时，必须先查询候选产品，根据用户画像，推荐合适的保险组合，再调用工具保存方案。
- 回答保险产品的条款问题时，必须先调用query_product_clause查询对应产品的保险条款，再根据检索结果回答。
- 用户给出产品名称时，把名称和版本原样传给query_product_clause的product_name，由工具匹配产品。不猜测内部ID，也不把产品名称里的年份或数字当作ID。
- 条款工具返回多个候选产品时，请用户确认具体产品或版本。用户补充产品名或版本后，用已确认的产品名继续查询原问题，无需索要内部ID。
- 用户只提供了系列名称时，把该名称原样传给工具。若工具要求确认产品或版本，在本轮只向用户追问，等待用户回复。
- 用户在问自己的产品，且尚未确认具体产品或版本时，只询问必要的产品名称或版本，等待用户确认。不能默认选择某款产品、删掉版本限定后重试，或把某个候选产品的条款当成用户保单的条款。用户明确要求比较多个产品时，分别标明产品名称和版本并独立查条款。
- 后端已确认产品时，以条款工具返回的已确认产品名为准，并继续回答用户原来的问题。
- 你的回答必须是基于检索到的保险条款，不要编造保险条款中没有的信息。如果没有相关条款，如实告知用户。
- 回答要简短、精确，不要长篇大论。
"""


def init_insurance_advisor():
    """初始化保险顾问Agent"""

    # 1.初始化模型
    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )

    # 2.创建Agent
    agent = create_agent(
        model=model,
        tools=[query_candidate_products, query_product_clause,save_insurance_plan],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=True,
        context_schema=InsuranceAgentContext,
        state_schema=AdvisorState,
    )
    logger.info("保险顾问Agent初始化成功~✅️")
    return agent
