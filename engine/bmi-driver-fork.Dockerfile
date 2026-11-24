# awiciroh/ngiab + greenspacedev/bmi-driver (per-catchment model_params), pinned to a commit.
# Same model libraries (/dmod/shared_libs) as ngen in the base image.
# Build: docker build -f engine/bmi-driver-fork.Dockerfile -t ngiab-bmidriver-fork:24bd5b8 engine/
FROM awiciroh/ngiab:latest
ARG BMI_DRIVER_REPO=https://github.com/greenspacedev/bmi-driver
ARG BMI_DRIVER_COMMIT=24bd5b8
RUN dnf install -y rust cargo netcdf-devel sqlite-devel pkgconf-pkg-config git clang-devel && dnf clean all
RUN git clone ${BMI_DRIVER_REPO} /opt/bmi-driver && cd /opt/bmi-driver && git checkout ${BMI_DRIVER_COMMIT} \
 && git log -1 --format='bmi-driver %h %ad %s' --date=short > /opt/bmi-driver/VERSION \
 && cargo build --release && cp target/release/bmi-driver /usr/local/bin/ && rm -rf target ~/.cargo/registry
