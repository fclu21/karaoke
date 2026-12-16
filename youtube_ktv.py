import tkinter as tk
from tkinter import messagebox, simpledialog
import webbrowser
import json
import os

# 儲存檔案名稱
DATA_FILE = "playlist.json"

class YouTubePlaylistApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🎵 我的 Python YouTube 歌單")
        self.root.geometry("500x400")

        self.songs = self.load_playlist()

        # UI 元件設定
        self.setup_ui()
        self.refresh_listbox()

    def setup_ui(self):
        # 上方輸入區
        input_frame = tk.Frame(self.root)
        input_frame.pack(pady=10, fill=tk.X, padx=10)

        tk.Label(input_frame, text="歌曲名稱:").pack(side=tk.LEFT)
        self.name_entry = tk.Entry(input_frame, width=20)
        self.name_entry.pack(side=tk.LEFT, padx=5)

        tk.Label(input_frame, text="YouTube 網址:").pack(side=tk.LEFT)
        self.url_entry = tk.Entry(input_frame, width=25)
        self.url_entry.pack(side=tk.LEFT, padx=5)

        add_btn = tk.Button(input_frame, text="新增", command=self.add_song, bg="#ff0000", fg="white")
        add_btn.pack(side=tk.LEFT, padx=5)

        # 中間清單區
        list_frame = tk.Frame(self.root)
        list_frame.pack(pady=10, fill=tk.BOTH, expand=True, padx=10)

        tk.Label(list_frame, text="👇 雙擊歌曲即可在瀏覽器中播放", fg="gray").pack(anchor=tk.W)

        self.listbox = tk.Listbox(list_frame, font=("Arial", 12))
        self.listbox.pack(fill=tk.BOTH, expand=True)

        # 綁定雙擊事件
        self.listbox.bind("<Double-Button-1>", self.play_song)

        # 下方按鈕區
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=5)

        play_btn = tk.Button(btn_frame, text="▶ 播放選取項目", command=self.play_selected, width=15)
        play_btn.pack(side=tk.LEFT, padx=5)

        del_btn = tk.Button(btn_frame, text="🗑 刪除選取項目", command=self.delete_song, width=15)
        del_btn.pack(side=tk.LEFT, padx=5)

    def load_playlist(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def save_playlist(self):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(self.songs, f, ensure_ascii=False, indent=2)

    def refresh_listbox(self):
        self.listbox.delete(0, tk.END)
        for song in self.songs:
            self.listbox.insert(tk.END, f"🎵 {song['name']}")

    def add_song(self):
        name = self.name_entry.get().strip()
        url = self.url_entry.get().strip()

        if not name or not url:
            messagebox.showwarning("警告", "請輸入歌曲名稱和 YouTube 網址！")
            return

        if "youtube.com" not in url and "youtu.be" not in url:
            messagebox.showwarning("警告", "請輸入有效的 YouTube 網址！")
            return

        self.songs.append({"name": name, "url": url})
        self.save_playlist()
        self.refresh_listbox()

        # 清空輸入框
        self.name_entry.delete(0, tk.END)
        self.url_entry.delete(0, tk.END)

    def get_selected_url(self):
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showinfo("提示", "請先選擇一首歌曲！")
            return None
        index = selection[0]
        return self.songs[index]["url"]

    def play_selected(self):
        url = self.get_selected_url()
        if url:
            self.play_song(url)

    def play_song(self, event_or_url):
        # 處理雙擊事件傳來的 event 物件，或直接傳入的 url 字串
        if isinstance(event_or_url, str):
            url = event_or_url
        else:
            url = self.get_selected_url()
            if not url:
                return

        print(f"正在開啟: {url}")
        webbrowser.open(url)

    def delete_song(self):
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showinfo("提示", "請先選擇要刪除的歌曲！")
            return

        index = selection[0]
        song_name = self.songs[index]["name"]

        if messagebox.askyesno("確認", f"確定要刪除「{song_name}」嗎？"):
            del self.songs[index]
            self.save_playlist()
            self.refresh_listbox()

if __name__ == "__main__":
    root = tk.Tk()
    app = YouTubePlaylistApp(root)
    root.mainloop()