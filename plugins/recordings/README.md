# recordings: find and open recordings

The **Open recording…** window of LIO-SAM Studio. It lists the recordings in a folder and two levels below it, and says which
cannot be used and why, such as an incomplete download. Folders that Linux may not read are skipped and counted; a search stops
after 10 seconds.

| File | |
|---|---|
| `files.py` | finds and checks recordings, and turns Windows paths into Linux paths and back; needs no window |
| `picker.py` | the window |

The checks are quick, so they cannot find every damaged file: they read the start and the end, not each message.

`patches/0007` adds the button to the app, which needs this folder. Test with `python3 tests/test_recordings.py`, in the same way as
[params](../params/README.md).
