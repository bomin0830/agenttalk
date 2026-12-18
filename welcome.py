"""첫 화면 안내: 서버가 처음 뜰 때(방이 비어 있을 때만) master 방 환영 글과 예시 방 하나를 만든다."""
import os
import store

EXAMPLE = "EXAMPLE-1"
MARK = ".welcomed"  # 한 번 만들면 다시 만들지 않는다(예시 방을 나가도)

WELCOME = """AgentTalk에 오신 것을 환영합니다.

이 방은 master 방입니다. master는 총괄 비서예요. 여기에 하고 싶은 일을 편하게 쓰면 master가 답하고, 필요하면 그 일만 맡는 담당 에이전트를 만들어 줍니다.

- 새 일을 맡기려면 왼쪽 위 [+ 추가]를 누르고 제목만 쓰세요. 그 일 전용 방과 담당 에이전트가 바로 생깁니다.
- 에이전트가 고를 것이 있으면 선택지 카드가 올라옵니다. 버튼만 누르면 됩니다.
- 에이전트가 컴퓨터에서 무언가 하려고 허락을 구하면 [허용]/[거절] 카드가 올라옵니다.
- 에이전트가 답을 쓰는 중에는 「답장 입력중」이 보입니다. 멈추고 싶으면 그 옆 X를 누르세요.
- 왼쪽 목록의 「예시 방」을 눌러 어떻게 쓰는지 둘러보세요."""

WELCOME_EN = """Welcome to AgentTalk.

This is the master room. master is your lead assistant. Write what you want done here, and master will answer and, if needed, create an agent dedicated to that task.

- To start a new task, click [+ Add] at the top left and just write a title. A room and an agent for that task are created right away.
- When the agent needs you to choose, an option card appears. Just click a button.
- When the agent asks permission to do something on your computer, an [Allow]/[Deny] card appears.
- While the agent is writing a reply, "typing a reply" is shown. Click the X next to it to stop.
- Click "Example room" in the list on the left to see how it works."""


def is_empty():
    """방이 하나도 없다(고정 방 글도 없음)."""
    if os.path.exists(os.path.join(store.ROOMS, MARK)):
        return False
    for r in store.list_rooms():
        if not r["fixed"] or store.messages(r["key"]):
            return False
    return not os.path.isdir(os.path.join(store.ROOMS, "_archive"))


def seed():
    """비어 있으면 환영 글·예시 방을 만들고 True."""
    if not is_empty():
        return False
    store.ensure_room("_master", store.FIXED["_master"])
    store.post("_master", {"from": store.MASTER, "role": "agent", "type": "TEXT", "text": WELCOME, "en": {"text": WELCOME_EN}})
    store.ensure_room(EXAMPLE, "예시 방 — 이렇게 씁니다", source="example")
    store.update_room(EXAMPLE, titleEn="Example room — how it works")  # 화면 English 모드용 제목
    sys_ = {"from": "system", "role": "system", "type": "TEXT"}
    store.post(EXAMPLE, dict(sys_, text="예시 방입니다. 실제 에이전트는 없고, 방이 어떻게 생겼는지 보여 주는 글만 있습니다. 다 봤으면 위 [채팅방 나가기]로 치워도 됩니다.",
                              en={"text": "This is an example room. There is no real agent; it only has messages that show what a room looks like. "
                                          "When you are done, you can remove it with [Leave room] above."}))
    store.post(EXAMPLE, {"from": "user", "role": "user", "type": "TEXT", "text": "다음 주 가족 여행 일정표를 만들어 줘. 1박 2일, 바닷가.",
                         "en": {"text": "Make a family trip itinerary for next week. One night, two days, by the sea."}})
    store.post(EXAMPLE, {"from": EXAMPLE, "role": "agent", "type": "REPORT", "stage": "준비", "progress": 30,
                         "text": "여행 일정표 — 후보 장소 3곳을 찾았습니다. 하나를 골라 주시면 일정표를 만들게요.",
                         "en": {"stage": "Prep", "text": "Trip itinerary — I found 3 candidate places. Pick one and I will make the itinerary."}})
    store.post(EXAMPLE, {"from": EXAMPLE, "role": "agent", "type": "DECISION", "title": "어디로 갈까요? (예시 카드 — 눌러 보세요)",
                         "text": "버튼을 누르면 답이 에이전트에게 전해집니다.",
                         "options": [{"key": "A", "label": "강릉", "recommended": True, "why": "기차로 2시간, 바다 가까움"},
                                     {"key": "B", "label": "속초", "recommended": False, "why": "시장·먹거리"},
                                     {"key": "C", "label": "태안", "recommended": False, "why": "조용한 해변"}],
                         "en": {"title": "Where should we go? (example card — try clicking)", "text": "Clicking a button sends your answer to the agent.",
                                "options": [{"key": "A", "label": "Gangneung", "recommended": True, "why": "2 hours by train, close to the sea"},
                                            {"key": "B", "label": "Sokcho", "recommended": False, "why": "Markets and food"},
                                            {"key": "C", "label": "Taean", "recommended": False, "why": "Quiet beaches"}]}})
    open(os.path.join(store.ROOMS, MARK), "w").write("1")
    return True
