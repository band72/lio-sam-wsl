# Sourced by the lio-sam commands: ROS 2, LIO-SAM and the folders for settings and maps.
export LIO_SAM_ROOT=/opt/lio-sam
# LIO_SAM_HOME comes from the Windows launcher: Documents\LIO-SAM. Maps there survive an update of the distro.
export LIO_SAM_HOME="${LIO_SAM_HOME:-$HOME/LIO-SAM}"
export LIO_SAM_CONFIG_DIR="${LIO_SAM_CONFIG_DIR:-$LIO_SAM_HOME/config}"
export LIO_SAM_MAPS_DIR="${LIO_SAM_MAPS_DIR:-$LIO_SAM_HOME/maps}"
export LIO_SAM_BAGS_DIR="${LIO_SAM_BAGS_DIR:-$LIO_SAM_HOME}"
export PYTHONPATH="$LIO_SAM_ROOT/python"
# Everything runs in this distro, so ROS 2 stays off the network.
export ROS_AUTOMATIC_DISCOVERY_RANGE="${ROS_AUTOMATIC_DISCOVERY_RANGE:-LOCALHOST}"
export RCUTILS_COLORIZED_OUTPUT=0
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"  # RViz's 3D engine needs X11, also under WSLg
set +u  # ROS 2's setup files read unset variables
source /opt/ros/jazzy/setup.bash
source "$LIO_SAM_ROOT/install/setup.bash"

mkdir -p "$LIO_SAM_CONFIG_DIR" "$LIO_SAM_MAPS_DIR"
for f in "$LIO_SAM_ROOT"/config/params*.yaml; do  # never replaces settings someone changed
  [ -e "$LIO_SAM_CONFIG_DIR/${f##*/}" ] || cp "$f" "$LIO_SAM_CONFIG_DIR/"
done
