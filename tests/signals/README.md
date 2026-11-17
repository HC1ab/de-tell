# tests/signals

신호 검사기 테스트를 신호마다 하나씩 둔다 (`test_s01_purple_primary.py` 등).
양성(신호가 잡혀야 하는 HTML)과 음성(잡히면 안 되는 HTML)을 모두 넣는다.
HTML 조각을 스타일 트리로 바꿀 때는 `tree_from_html` 픽스처를 쓴다 (tests/conftest.py).
