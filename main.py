"""
K-apt 더샵청주퍼스트파크 입찰 모니터링 메인 실행기
"""

import sys
import os
import time
import argparse

# Windows 콘솔 인코딩 설정
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

# 경로 추가
sys.path.insert(0, os.path.dirname(__file__))


from kapt_scraper import KaptScraper
from kapt_analyzer import analyze_bid
from kapt_notifier import send_windows_notification, generate_html_report, generate_kakao_text
from kapt_db import detect_changes

def run_check(apt_name="더샵청주퍼스트파크", fetch_details=True, auto_open=False, verbose=True):
    """
    K-apt에서 단지 관련 입찰을 조회하고, 신규/변경 항목을 감지하여 알림을 발송합니다.
    """
    print(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] 🔍 K-apt '{apt_name}' 입찰 정보 수집 시작...")

    scraper = KaptScraper()
    # 1. 공개경쟁입찰 수집
    public_bids = scraper.fetch_bids(apt_name=apt_name, days=365)
    print(f"-> 공개입찰: {len(public_bids)}건 수집")

    # 2. 수의계약 수집
    private_bids = scraper.fetch_private_contracts(apt_name=apt_name, days=365)
    print(f"-> 수의계약: {len(private_bids)}건 수집")

    # 상세 정보 조회
    if fetch_details:
        print("-> 공개입찰 상세 정보(참여업체, 투찰금액, 관리소 정보) 분석 중...")
        for b in public_bids:
            if b.get("bid_num"):
                b["detail"] = scraper.fetch_bid_detail(b["bid_num"], b.get("type_code", 1))

        print("-> 수의계약 상세 정보(계약사유, 계약업체 등) 분석 중...")
        # 최근 수의계약 위주로 상세 정보 로드 (상위 30건)
        for b in private_bids[:30]:
            if b.get("bid_num"):
                b["detail"] = scraper.fetch_private_contract_detail(b["bid_num"])

    # 통합 및 일자순 정렬
    all_bids = sorted(public_bids + private_bids, key=lambda x: x.get("date", ""), reverse=True)
    print(f"-> 총 {len(all_bids)}건(공개 {len(public_bids)}건 + 수의 {len(private_bids)}건) 통합 분석 진행")

    # 위험 분석 및 요약 수행
    analyzed_items = []
    for b in all_bids:
        analysis = analyze_bid(b, b.get("detail"))
        analyzed_items.append({
            "bid": b,
            "analysis": analysis
        })

    # 신규/변경 입찰 감지
    new_bids, updated_bids = detect_changes(all_bids)

    # 콘솔 출력
    if verbose:
        print("\n" + "=" * 70)
        print(f"  🏢 [{apt_name}] K-apt 입찰·공시 분석 요약")
        print("=" * 70)

        for item in analyzed_items:
            b = item["bid"]
            a = item["analysis"]
            print(f"\n[{b.get('type_name')}] {b.get('title')}")
            print(f"  • 상태: {b.get('status')} | 낙찰금액: {b.get('amount')}원 | 일자: {b.get('date')}")
            if a.get("risk_tags"):
                print(f"  • ⚠️ 주의포인트: {', '.join(a['risk_tags'])}")

        print("\n" + "-" * 70)
        print(f"📊 감지 결과: 신규 등록 {len(new_bids)}건 / 상태 변경 {len(updated_bids)}건")
        print("-" * 70)

    # 알림 발송 (신규 또는 상태 변경 건이 있을 경우)
    if new_bids:
        for nb in new_bids:
            title = f"🚨 [K-apt 신규 입찰] {apt_name}"
            msg = f"{nb.get('title')}\n상태: {nb.get('status')} | {nb.get('type_name')}"
            send_windows_notification(title, msg)
            print(f"🔔 윈도우 알림 발송 완료: {nb.get('title')}")

    if updated_bids:
        for ub in updated_bids:
            title = f"📢 [K-apt 상태 변경] {apt_name}"
            msg = f"{ub.get('title')}\n{ub.get('previous_status')} ➔ {ub.get('status')}"
            send_windows_notification(title, msg)
            print(f"🔔 윈도우 상태변경 알림 발송 완료: {ub.get('title')}")

    # HTML 리포트 및 모바일 공유 파일 생성
    report_file, mobile_file = generate_html_report(analyzed_items, auto_open=auto_open, apt_name=apt_name)
    print(f"\n📄 최신 리포트 대시보드가 생성되었습니다:\n   {report_file}")
    print(f"\n📱 [카카오톡 전송용 모바일 파일이 생성되었습니다!]:\n   👉 {mobile_file}")

    # 카카오톡 채팅방용 요약 텍스트 생성 및 저장
    kakao_text = generate_kakao_text(analyzed_items, apt_name=apt_name)
    root_folder = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    kakao_txt_path = os.path.join(root_folder, "카카오톡_공유용_요약문.txt")
    with open(kakao_txt_path, "w", encoding="utf-8") as f:
        f.write(kakao_text)

    # 윈도우 클립보드에 자동 복사
    from kapt_notifier import copy_to_clipboard
    if copy_to_clipboard(kakao_text):
        print(f"📋 카카오톡 요약문이 클립보드에 자동 복사되었습니다! (카톡 대화방에서 Ctrl+V 하시면 바로 전송됩니다)")
    print(f"📁 텍스트 파일 저장 위치: {kakao_txt_path}")

    return analyzed_items, new_bids, updated_bids

def start_daemon(apt_name="더샵청주퍼스트파크", interval_minutes=60):
    """
    백그라운드에서 지정된 간격으로 주기적으로 모니터링을 수행합니다.
    """
    print(f"\n🚀 [데몬 모드] K-apt '{apt_name}' 자동 모니터링이 시작되었습니다.")
    print(f"주기: {interval_minutes}분마다 자동 확인 (종료하려면 Ctrl+C를 누르세요)\n")

    while True:
        try:
            run_check(apt_name=apt_name, fetch_details=True, auto_open=False, verbose=False)
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] 모니터링 중 일시적 오류: {e}")

        time.sleep(interval_minutes * 60)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="K-apt 더샵청주퍼스트파크 입찰 모니터링")
    parser.add_argument("--apt", default="더샵청주퍼스트파크", help="모니터링 대상 아파트명")
    parser.add_argument("--open", action="store_true", help="리포트 브라우저 자동 열기")
    parser.add_argument("--daemon", action="store_true", help="백그라운드 주기 실행 모드")
    parser.add_argument("--interval", type=int, default=60, help="데몬 주기 (분)")

    args = parser.parse_args()

    if args.daemon:
        start_daemon(apt_name=args.apt, interval_minutes=args.interval)
    else:
        run_check(apt_name=args.apt, fetch_details=True, auto_open=args.open, verbose=True)
