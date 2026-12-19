"""Open Model Studio with the prepared environment, including from pythonw."""
import sys
sys.dont_write_bytecode = True

if __name__ == "__main__":
    try:
        import tester
        exit_code = tester.main()
    except Exception:
        import traceback
        from pathlib import Path
        folder = Path(__file__).resolve().parent / ".cache"
        folder.mkdir(exist_ok=True)
        (folder / "startup-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,
                "Model Studio could not open. Run run.cmd gui in a terminal to see the error. Details are saved in Nesteruks/tester/.cache/startup-error.log.",
                "Model Studio", 0x10)
        else:
            traceback.print_exc()
        exit_code = 1
    raise SystemExit(exit_code)
