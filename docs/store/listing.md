# Store listing: recommended text and settings

Only the description and one screenshot are required. Everything here is a draft for the Owner to edit. It describes what is in the app, without prices, rankings or promises.

## Settings

| Field | Recommendation |
|---|---|
| Name | LangStudyGuard, without added keywords |
| Category | Education |
| Price | Free |
| Audience for the first submission | **Private audience** with a few known testers. A product can go from private to public, but not back. |
| Publishing hold | "Don't publish this submission until I select Publish now" |
| Declaration: generative AI features | **Yes** |
| Declaration: purchases outside the Store | No |
| Declaration: data in automatic OneDrive backups | **No.** The folder holds the sign-in of this PC. |
| Declaration: alternate drives | No, until it is tested |
| Declaration: accessibility guidelines | No, it has not been tested |
| Privacy Policy URL | https://langstudyguard.com/privacy |
| Website | https://langstudyguard.com |
| Listing languages | English and Vietnamese, the two languages of the menus |

The account itself is for people of 18 and older. Answer the age rating questions truthfully: the app shows text made by AI, has an online account, and has no chat or sharing between users.

## English

**Short description** (under 270 characters)

> Learn words in seven languages, a few at a time, and then read and listen with those same words. LangStudyGuard plans what to review each day. Optional: a study lock and a fox that brings you a word now and then.

**Description**

> LangStudyGuard helps you study a little every day.
>
> Choose Dutch, English, French, German, Spanish, Italian or Portuguese. Each day the app picks the words that are due and a few new ones. Then you can read a short text or do a listening exercise with the words you just studied.
>
> • Word practice that comes back at the right time
> • Your own word list, with a mistake book and progress
> • Reading and listening at your level
> • Feedback on sentences you write
> • Your words and progress in your account, on each of your PCs
> • Menus in English and Vietnamese
>
> You decide how much the app may do. These are all off until you turn them on:
> • Study lock: the study page fills the screen until you finish. You can always leave, with your code or without it.
> • Start with Windows
> • Fox reminders: a small fox crosses the top of your screen with a word. While this is on, the app keeps running in the notification area after you close its window.
>
> About AI: readings, listening exercises, sentence feedback and word suggestions are made by generative AI while you use the app. They can contain mistakes. You can report AI content inside the app.
>
> Good to know: you need a free account and must be 18 or older. AI features need an internet connection and have a daily limit. Listening uses the voices installed in Windows, so it depends on your PC which languages can be heard.

**Features**: Daily plan with words that are due · Seven study languages · Reading and listening with your own words · Feedback on your sentences · Mistake book and progress · Sync between your PCs · Optional study lock that you can always leave · Optional fox reminders

## Tiếng Việt

**Mô tả ngắn**

> Học từ vựng bảy ngôn ngữ, mỗi ngày một ít, rồi đọc và nghe với chính những từ đó. LangStudyGuard chọn sẵn từ cần ôn mỗi ngày. Tùy chọn: khóa màn hình khi học và chú cáo thỉnh thoảng mang từ đến cho bạn.

**Mô tả**

> LangStudyGuard giúp bạn học mỗi ngày một ít.
>
> Chọn tiếng Hà Lan, Anh, Pháp, Đức, Tây Ban Nha, Ý hoặc Bồ Đào Nha. Mỗi ngày app chọn những từ đến lúc ôn và vài từ mới. Sau đó bạn đọc một bài ngắn hoặc làm bài nghe với những từ vừa học.
>
> • Từ quay lại đúng lúc cần ôn
> • Sổ từ của riêng bạn, có sổ lỗi sai và tiến độ
> • Bài đọc và bài nghe đúng trình độ
> • Nhận xét cho câu bạn viết
> • Từ và tiến độ lưu trong tài khoản, dùng được trên các máy của bạn
> • Giao diện tiếng Việt và tiếng Anh
>
> Bạn quyết định app được làm gì. Những phần sau đều tắt cho đến khi bạn bật:
> • Khóa màn hình khi học: trang học chiếm cả màn hình cho đến khi học xong. Bạn luôn thoát được, có mã hoặc không cần mã.
> • Mở cùng Windows
> • Cáo nhắc từ: chú cáo nhỏ đạp xe ngang phía trên màn hình với một từ. Khi bật, app vẫn chạy ở góc màn hình sau khi bạn đóng cửa sổ.
>
> Về AI: bài đọc, bài nghe, nhận xét câu và gợi ý từ do AI tạo ra trong lúc bạn dùng app, nên có thể sai. Bạn có thể báo cáo nội dung AI ngay trong app.
>
> Cần biết: bạn cần một tài khoản miễn phí và từ 18 tuổi trở lên. Các phần dùng AI cần có mạng và có giới hạn mỗi ngày. Phần nghe dùng giọng đọc có sẵn trong Windows, nên tùy máy mà nghe được ngôn ngữ nào.

## Pictures

- At least one, better four or more, PNG, 1366 x 768 or larger, from the **final** version with invented data: Home, a word card, a reading with the AI label visible, the lock question, Settings.
- One 300 x 300 tile icon.
- The pictures in `docs/assets/screenshots` are from before v1.7.0 and must not be used.

## Why the app needs `runFullTrust`

Paste this in **Submission options > Restricted capabilities**:

> LangStudyGuard is a classic desktop program written in Python with the Tk window library, packaged as MSIX. It needs runFullTrust because it runs as an ordinary Win32 process: Tk windows, an optional full-screen study page, an optional notification-area icon, the Windows voices, Windows DPAPI for the user's emergency code, and SQLite files in the app's own data folder. It runs with the rights of the signed-in user, never asks for administrator rights, installs no driver or service, and changes no system setting. The Windows startup task is off until the user turns it on.
