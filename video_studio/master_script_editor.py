"""Local one-box Studio editor; autosave locally, sync privately via GitHub CLI."""
from pathlib import Path
import os
import subprocess
import tempfile

REPO = 'mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST'
SECRET = 'STUDIO_MASTER_SCRIPT'
LIMIT = 48 * 1024
DEFAULT_PATH = Path.home() / '.vortex-studio' / 'master-script.txt'
TEMPLATE = """# VORTEX Studio – Master Script

## INTRO & HOOK

## INTRO BRIEF / WHY?

## MY GAMEWEEK REVIEW

## TEAM STATISTICS

## TOP xG PLAYERS

## DEFCON MONSTERS

## GAME STATE ANALYSIS

## OPPONENT EXPLOIT MATRIX

## TRANSFER MARKET & OWNERSHIP

## TOP xPts – NEXT 6 GAMEWEEKS

## CHIP STRATEGY

## FINAL THOUGHTS
"""


def save_script(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix='.script-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def sync_script(text, run=subprocess.run):
    payload = text.encode('utf-8')
    if not text.strip():
        raise ValueError('The script is empty.')
    if len(payload) > LIMIT:
        raise ValueError('Script saved locally, but GitHub allows only 48 KB per secret.')
    try:
        result = run(['gh', 'secret', 'set', SECRET, '--repo', REPO],
                     input=payload, capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError('GitHub CLI unavailable or timed out. Check gh auth login.') from None
    if result.returncode:
        raise RuntimeError('GitHub sync failed. Check GitHub CLI authentication and repository access.')


def main():
    import tkinter as tk
    from tkinter import ttk, messagebox
    import threading

    root = tk.Tk()
    root.title('VORTEX Studio – Master Script')
    root.geometry('1050x750')
    root.configure(bg='#151124')
    ttk.Label(root, text='VORTEX STUDIO  /  MASTER SCRIPT', font=('Arial', 18, 'bold')).pack(anchor='w', padx=20, pady=12)
    ttk.Label(root, text='Paste everything here. Your script is saved locally; sync once per revision.').pack(anchor='w', padx=20)
    frame = ttk.Frame(root)
    frame.pack(fill='both', expand=True, padx=20, pady=12)
    scroll = ttk.Scrollbar(frame)
    scroll.pack(side='right', fill='y')
    editor = tk.Text(frame, wrap='word', undo=True, font=('Arial', 13), yscrollcommand=scroll.set,
                     bg='#201b32', fg='#f2f2f2', insertbackground='white', padx=12, pady=12)
    editor.pack(fill='both', expand=True)
    scroll.config(command=editor.yview)
    try:
        initial = DEFAULT_PATH.read_text(encoding='utf-8') if DEFAULT_PATH.exists() else TEMPLATE
    except (OSError, UnicodeError):
        messagebox.showerror('Studio', 'Could not reopen the saved script. Existing file has not been changed.')
        root.destroy()
        return
    editor.insert('1.0', initial)
    editor.edit_modified(False)
    status = tk.StringVar(value='Local draft ready.')
    sync_busy = False
    pending = None

    def content():
        return editor.get('1.0', 'end-1c')

    def save():
        nonlocal pending
        pending = None
        try:
            save_script(DEFAULT_PATH, content())
            status.set('Saved locally. Sync when ready to use this revision in GitHub.')
            return True
        except OSError:
            status.set('Local save failed. Keep this window open and check disk permissions.')
            return False

    def changed(_event=None):
        nonlocal pending
        if not editor.edit_modified():
            return
        editor.edit_modified(False)
        if pending is not None:
            root.after_cancel(pending)
        pending = root.after(300, save)

    def sync():
        nonlocal sync_busy
        if sync_busy or not save():
            return
        text = content()
        sync_busy = True
        sync_button.config(state='disabled')
        status.set('Syncing script privately…')
        import queue
        result = queue.Queue()

        def worker():
            try:
                sync_script(text)
                result.put(None)
            except (ValueError, RuntimeError) as exc:
                result.put(str(exc))

        def poll():
            nonlocal sync_busy
            try:
                error = result.get_nowait()
            except queue.Empty:
                root.after(100, poll)
                return
            sync_busy = False
            sync_button.config(state='normal')
            if error:
                status.set(error)
            elif content() == text:
                status.set('Synced privately. Ready for the Studio input workflow.')
            else:
                status.set('Previous revision synced. New edits saved locally; sync again.')

        threading.Thread(target=worker, daemon=True).start()
        root.after(100, poll)

    def close():
        if sync_busy:
            messagebox.showwarning('Studio', 'Sync is in progress.')
            return
        if save() or messagebox.askyesno('Studio', 'Local save failed. Close without saving?'):
            root.destroy()

    editor.bind('<<Modified>>', changed)
    controls = ttk.Frame(root)
    controls.pack(fill='x', padx=20, pady=(0, 8))
    sync_button = ttk.Button(controls, text='Save & Sync to Studio', command=sync)
    sync_button.pack(side='left')
    ttk.Label(controls, textvariable=status, wraplength=720).pack(side='left', padx=12)
    root.protocol('WM_DELETE_WINDOW', close)
    root.mainloop()


if __name__ == '__main__':
    main()
