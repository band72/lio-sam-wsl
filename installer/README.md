# installer/

`install.ps1` installs LIO-SAM Studio for the current user, without administrator rights. Usage and options are at the top
of the file; the user's view is in [../docs/README.md](../docs/README.md).

- The WSL distro is `LIO-SAM-Studio`, in `%LOCALAPPDATA%\Programs\LIO-SAM-Studio\distro`. A distro with that name made by
  anything else is never touched.
- Updating replaces the distro. It asks first if there are files in the Linux home folder.
- `Documents\LIO-SAM` is never deleted.
