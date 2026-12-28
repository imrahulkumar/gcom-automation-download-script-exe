"""Log in to the CP PLUS web view and configure a CAM5 video clip export."""

import argparse
import getpass
import os
import sys
import traceback
from datetime import date

from credential_store import delete_saved_password, load_saved_password, save_password
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


URL = os.getenv("CPPLUS_URL", "https://192.168.29.142/#/")
USERNAME = os.getenv("CPPLUS_USERNAME", "admin")
PROTOCOL = os.getenv("CPPLUS_PROTOCOL", "TCP")
DESTINATION = r"C:\Users\NSUT-WC\Documents\gcom-record\automation"
MAX_ATTEMPTS_PER_EXPORT = 2


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--date",
        action="append",
        help="Recording date in YYYY-MM-DD format (prompts if omitted).",
    )
    parser.add_argument(
        "--camera",
        action="append",
        type=int,
        choices=(1, 2, 3, 4, 5, 6),
        help="Camera to export (repeatable; defaults to CAM5 and CAM6).",
    )
    parser.add_argument(
        "--export-folder",
        default=DESTINATION,
        help="Folder to use for video exports.",
    )
    parser.add_argument(
        "--save-password",
        action="store_true",
        help="Prompt for the password, save it in Windows Credential Manager, and run.",
    )
    parser.add_argument(
        "--forget-password",
        action="store_true",
        help="Remove the saved CP PLUS password from Windows Credential Manager and exit.",
    )
    return parser.parse_args()


def get_date(value: str | None) -> date:
    while True:
        raw_value = value or input("Recording date (YYYY-MM-DD): ").strip()
        try:
            return date.fromisoformat(raw_value)
        except ValueError:
            if value:
                raise SystemExit("Date must be a valid date in YYYY-MM-DD format.")
            print("Enter a valid date in YYYY-MM-DD format.")


def click_video_trim_and_save(frame, all_frames=()) -> None:
    search_frames = [frame] + [candidate for candidate in all_frames if candidate != frame]
    for search_frame in search_frames:
        controls = search_frame.locator(".cut_box.cut_show .cut_operation:visible")
        if controls.count() >= 2:
            print("Clicking the first .cut_operation (video trim)", flush=True)
            controls.nth(0).click()
            controls = search_frame.locator(".cut_box.cut_show .cut_operation:visible")
            if controls.count() < 2:
                raise RuntimeError("The save control disappeared after clicking video trim.")
            print("Clicking the second .cut_operation (save)", flush=True)
            controls.nth(1).click()
            return
    raise RuntimeError(
        "Could not find two .cut_operation controls inside .cut_box.cut_show. "
        "Expected the first control to trim video and the second to save."
    )


def select_recording_date(frame, recording_date: date) -> None:
    selects = frame.locator("select:visible")
    if selects.count() >= 2:
        selects.nth(0).select_option(label=str(recording_date.year))
        selects.nth(1).select_option(label=recording_date.strftime("%b"))
    else:
        viewport = frame.locator("body").evaluate("el => ({w: innerWidth, h: innerHeight})")

        def calendar_matches(label: str, upper_y: float = 0.65):
            matches = frame.get_by_text(label, exact=True)
            found = []
            for match_index in range(matches.count()):
                match = matches.nth(match_index)
                if not match.is_visible():
                    continue
                box = match.bounding_box()
                if box and box["x"] > viewport["w"] * 0.72 and box["y"] < viewport["h"] * upper_y:
                    found.append(match)
            return found

        # The device firmware draws these as custom dropdowns instead of
        # native <select> elements. Click the displayed value, then its option.
        year_matches = [
            (label, calendar_matches(label, 0.3))
            for label in ("2020", "2021", "2022", "2023", "2024", "2025", "2026", "2027", "2028", "2029", "2030")
        ]
        current_year = next((label for label, found in year_matches if found), None)
        target_year = str(recording_date.year)
        if current_year is None:
            calendar_controls = frame.locator("body").evaluate(
                """body => Array.from(body.querySelectorAll(
                    'input,button,[role],select,[class]'
                )).filter(el => {
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width && r.height && s.visibility !== 'hidden' && s.display !== 'none'
                        && r.x > innerWidth * 0.65 && r.y < innerHeight * 0.4;
                }).slice(0, 80).map(el => {
                    const r = el.getBoundingClientRect();
                    return {
                        tag: el.tagName, text: (el.innerText || el.textContent || '').trim().slice(0, 45),
                        value: el.value || '', role: el.getAttribute('role'),
                        aria: el.getAttribute('aria-label'), title: el.title,
                        cls: typeof el.className === 'string' ? el.className.slice(0, 70) : '',
                        x: Math.round(r.x), y: Math.round(r.y)
                    };
                })"""
            )
            raise RuntimeError(
                "Could not identify the displayed year in the recording calendar. "
                f"Visible calendar controls (no password values): {calendar_controls}"
            )
        if current_year != target_year:
            calendar_matches(current_year, 0.3)[-1].click()
            target_year_matches = calendar_matches(target_year)
            if not target_year_matches:
                raise RuntimeError(f"Year {target_year} was not available in the calendar.")
            target_year_matches[-1].click()

        month_names = (
            "Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        )
        current_month = next(
            (month for month in month_names if calendar_matches(month, 0.3)), None
        )
        target_month = recording_date.strftime("%b")
        if current_month is None:
            raise RuntimeError("Could not identify the displayed month in the recording calendar.")
        if current_month != target_month:
            calendar_matches(current_month, 0.3)[-1].click()
            target_month_matches = calendar_matches(target_month)
            if not target_month_matches:
                full_month = recording_date.strftime("%B")
                target_month_matches = calendar_matches(full_month)
            if not target_month_matches:
                raise RuntimeError(f"Month {target_month} was not available in the calendar.")
            target_month_matches[-1].click()

    # The calendar sits in the right hand panel. Restrict matching day numbers
    # to that panel so the date cannot be confused with timeline labels.
    matches = frame.get_by_text(str(recording_date.day), exact=True)
    viewport = frame.locator("body").evaluate("el => ({w: innerWidth, h: innerHeight})")
    candidates = []
    for index in range(matches.count()):
        item = matches.nth(index)
        if not item.is_visible():
            continue
        box = item.bounding_box()
        if box and box["x"] > viewport["w"] * 0.72 and box["y"] < viewport["h"] * 0.65:
            candidates.append(item)
    if not candidates:
        raise RuntimeError(
            f"Could not find day {recording_date.day} in the calendar after selecting "
            f"{recording_date:%B %Y}."
        )
    day_label = candidates[-1]
    calendar_cell = day_label.locator(
        "xpath=ancestor-or-self::div[contains(@class, 'ant-picker-cell-inner')][1]"
    )
    if calendar_cell.count():
        calendar_cell.click()
    else:
        day_label.click()


def set_camera_selected(frame, camera_name: str, selected: bool) -> None:
    camera = frame.get_by_text(camera_name, exact=True).last
    camera.wait_for(state="visible", timeout=15000)
    changed = camera.evaluate(
        """(el, selected) => {
            let row = el.closest('tr');
            if (!row) {
                for (let parent = el.parentElement; parent; parent = parent.parentElement) {
                    if (parent.querySelector('.ant-checkbox')) { row = parent; break; }
                }
            }
            const checkbox = row && row.querySelector('.ant-checkbox');
            if (!checkbox) return false;
            const checked = checkbox.classList.contains('ant-checkbox-checked');
            if (checked !== selected) checkbox.click();
            return true;
        }""",
        selected,
    )
    if not changed:
        raise RuntimeError(f"Could not find the checkbox in the {camera_name} row.")


def select_camera(frame, camera_number_to_keep: int) -> None:
    for camera_number in range(1, 9):
        set_camera_selected(
            frame,
            f"CAM{camera_number}",
            camera_number == camera_number_to_keep,
        )


def find_login_frame(page):
    for frame in page.frames:
        fields = frame.locator("input:visible")
        try:
            fields.first.wait_for(state="visible", timeout=15000)
        except PlaywrightTimeoutError:
            continue
        if fields.count() >= 2:
            return frame, fields
    return None, None


def find_video_frame(page):
    for frame in page.frames:
        camera = frame.get_by_text("CAM5", exact=True)
        try:
            camera.first.wait_for(state="visible", timeout=15000)
            return frame
        except PlaywrightTimeoutError:
            continue
    frame_urls = [frame.url for frame in page.frames]
    raise RuntimeError(
        f"The Video page did not show its CAM5 list. Current page: {page.url}; frames: {frame_urls}"
    )


def run_export(page, recording_date: date, camera_number: int, password: str, destination: str):
    camera_name = f"CAM{camera_number}"
    print(f"Opening {URL} for {recording_date:%Y-%m-%d} / {camera_name}", flush=True)
    page.goto(URL, wait_until="domcontentloaded", timeout=60000)

    video_tile = page.get_by_text("VIDEO", exact=True).first
    already_logged_in = False
    try:
        video_tile.wait_for(state="visible", timeout=3000)
        already_logged_in = True
        print("Existing browser session is already logged in.", flush=True)
    except PlaywrightTimeoutError:
        pass

    if not already_logged_in:
        print("Finding login fields", flush=True)
        login_frame, visible_inputs = find_login_frame(page)
        if login_frame is None or visible_inputs is None:
            raise RuntimeError("Could not find the visible username and password fields.")
        visible_inputs.nth(0).fill(USERNAME)
        visible_inputs.nth(1).fill(password)

        protocol_selector = login_frame.locator("select").first
        if protocol_selector.count() > 0:
            try:
                protocol_selector.select_option(label=PROTOCOL)
            except PlaywrightTimeoutError:
                protocol_selector.select_option(value=PROTOCOL.lower())

        print("Submitting login", flush=True)
        login_button = login_frame.get_by_role("button", name="Login", exact=True)
        if login_button.count() == 0:
            login_button = login_frame.get_by_text("Login", exact=True).last
        login_button.click()

    print("Opening Video page", flush=True)
    video_tile = page.get_by_text("VIDEO", exact=True).first
    video_tile.wait_for(state="visible", timeout=30000)
    try:
        with page.expect_popup(timeout=4000) as popup_info:
            video_tile.click()
        video_page = popup_info.value
    except PlaywrightTimeoutError:
        video_page = page
        try:
            video_page.wait_for_url("**/index/video/**", timeout=20000)
        except PlaywrightTimeoutError:
            pass
    video_frame = find_video_frame(video_page)

    print(f"Selecting recording date {recording_date:%Y-%m-%d}", flush=True)
    select_recording_date(video_frame, recording_date)
    print(f"Clearing CAM1-CAM8 and selecting {camera_name}", flush=True)
    select_camera(video_frame, camera_number)
    print("Trimming video and saving the clip", flush=True)
    click_video_trim_and_save(video_frame, video_page.frames)

    print("Configuring the Video Clip modal", flush=True)
    video_frame.get_by_text("Video Clip", exact=True).last.wait_for(
        state="visible", timeout=15000
    )
    modal = video_frame.locator(".ant-modal:visible").last
    if modal.count() == 0:
        modal_title = video_frame.get_by_text("Video Clip", exact=True).last
        modal = modal_title.locator("xpath=ancestor::*[contains(@class, 'modal')][1]")
    path_field = modal.locator(
        'input:visible[placeholder*="path" i], input:visible[name*="path" i], '
        'input:visible[id*="path" i]'
    ).first
    if path_field.count() == 0:
        path_field = modal.locator("input:visible").first
    if path_field.count() == 0:
        raise RuntimeError("Could not find the path field inside the Video Clip modal.")
    if not path_field.is_disabled() and path_field.is_editable():
        path_field.fill(destination)
    current_path = path_field.input_value()
    normalize_path = lambda value: value.replace("/", "\\").rstrip("\\").casefold()
    if normalize_path(current_path) != normalize_path(destination):
        path_field.evaluate(
            """(el, value) => {
                el.disabled = false;
                el.readOnly = false;
                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                setter.call(el, value);
                el.dispatchEvent(new Event('input', {bubbles:true}));
                el.dispatchEvent(new Event('change', {bubbles:true}));
            }""",
            destination,
        )
        current_path = path_field.input_value()
    if normalize_path(current_path) != normalize_path(destination):
        raise RuntimeError(f"Path field did not accept the requested folder. Current value: {current_path!r}")
    print(f"Video Clip path set to {current_path}", flush=True)

    format_selects = modal.locator("select:visible")
    if format_selects.count():
        format_selects.last.select_option(label="MP4")
    else:
        current_format = modal.get_by_text("CPV", exact=True).last
        current_format.wait_for(state="visible", timeout=10000)
        current_format.click()
        mp4_option = video_frame.get_by_text("MP4", exact=True).last
        mp4_option.wait_for(state="visible", timeout=10000)
        mp4_option.click()

    ok_button = modal.get_by_role("button", name="OK", exact=True).last
    if ok_button.count() == 0:
        ok_button = modal.get_by_text("OK", exact=True).last
    ok_button.click()
    try:
        modal.wait_for(state="hidden", timeout=3000)
    except PlaywrightTimeoutError:
        print("Video Clip modal is still open; waiting 2 seconds and retrying OK once.", flush=True)
        page.wait_for_timeout(2000)
        if modal.is_visible():
            retry_button = modal.get_by_role("button", name="OK", exact=True).last
            if retry_button.count() == 0:
                retry_button = modal.get_by_text("OK", exact=True).last
            retry_button.click()
        try:
            modal.wait_for(state="hidden", timeout=30000)
        except PlaywrightTimeoutError as error:
            modal_text = modal.inner_text()
            raise RuntimeError(
                f"Clicked OK twice, but the Video Clip modal stayed open. "
                f"Modal text: {modal_text!r}"
            ) from error
    print(
        f"Submitted {camera_name} clip export for {recording_date:%Y-%m-%d} "
        f"to {destination} as MP4.",
        flush=True,
    )
    return video_page


def main() -> int:
    args = parse_args()
    if args.save_password and args.forget_password:
        raise SystemExit("Choose either --save-password or --forget-password.")
    if args.forget_password:
        was_deleted = delete_saved_password()
        print(
            "Saved CP PLUS password removed from Windows Credential Manager."
            if was_deleted
            else "There was no saved CP PLUS password to remove."
        )
        return 0

    recording_dates = [get_date(value) for value in args.date] if args.date else [get_date(None)]
    camera_numbers = args.camera or [5, 6]
    destination = args.export_folder.strip()
    if not destination:
        raise SystemExit("Export folder cannot be empty.")
    if args.save_password:
        password = getpass.getpass("Device password to save: ")
        confirmation = getpass.getpass("Confirm device password: ")
        if password != confirmation:
            raise SystemExit("The passwords did not match; nothing was saved.")
        save_password(password)
        print("Password saved in Windows Credential Manager.", flush=True)
    else:
        password = os.getenv("CPPLUS_PASSWORD") or load_saved_password()
        if password is None:
            password = getpass.getpass("Device password: ")
    if not password:
        print("A device password is required.", file=sys.stderr)
        return 2

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        contexts = []
        successful_exports = []
        failed_exports = []
        for recording_date in recording_dates:
            for camera_number in camera_numbers:
                camera_name = f"CAM{camera_number}"
                export_succeeded = False
                for attempt in range(1, MAX_ATTEMPTS_PER_EXPORT + 1):
                    print(
                        f"\n=== Window for {recording_date:%Y-%m-%d} / {camera_name} "
                        f"(attempt {attempt}/{MAX_ATTEMPTS_PER_EXPORT}) ===",
                        flush=True,
                    )
                    context = browser.new_context(ignore_https_errors=True)
                    page = context.new_page()
                    try:
                        run_export(page, recording_date, camera_number, password, destination)
                        contexts.append(context)
                        successful_exports.append((recording_date, camera_name))
                        export_succeeded = True
                        break
                    except Exception as error:
                        print(
                            f"\n[ERROR {recording_date:%Y-%m-%d} {camera_name}] "
                            f"{type(error).__name__}: {error}",
                            file=sys.stderr,
                            flush=True,
                        )
                        traceback.print_exc()
                        print(
                            f"Closing the failed {camera_name} window for "
                            f"{recording_date:%Y-%m-%d}.",
                            flush=True,
                        )
                        context.close()
                        if attempt < MAX_ATTEMPTS_PER_EXPORT:
                            print("Retrying this date and camera in a new window.", flush=True)
                if not export_succeeded:
                    failed_exports.append((recording_date, camera_name))

        print(
            f"\nOpened {len(contexts)} separate browser window(s). "
            f"Submitted: {[(d.isoformat(), c) for d, c in successful_exports]}; "
            f"failed: {[(d.isoformat(), c) for d, c in failed_exports]}. "
            "Close the browser when finished.",
            flush=True,
        )
        for context in contexts:
            if context.pages:
                try:
                    context.wait_for_event("close", timeout=0)
                except PlaywrightTimeoutError:
                    pass
        if browser.is_connected():
            browser.close()
    return 0 if not failed_exports else 1


if __name__ == "__main__":
    raise SystemExit(main())
