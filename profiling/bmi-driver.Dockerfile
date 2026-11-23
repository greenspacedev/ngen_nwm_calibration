# awiciroh/ngiab + joshcu/bmi-driver built against the same model libraries (/dmod/shared_libs).
# Build: docker build -f profiling/bmi-driver.Dockerfile -t ngiab-bmidriver:local profiling/
FROM awiciroh/ngiab:latest
RUN dnf install -y rust cargo netcdf-devel sqlite-devel pkgconf-pkg-config git clang-devel && dnf clean all
RUN git clone --depth 1 https://github.com/joshcu/bmi-driver /opt/bmi-driver \
 && cd /opt/bmi-driver && git log -1 --format='bmi-driver %h %ad' --date=short > /opt/bmi-driver/VERSION \
 && cargo build --release && cp target/release/bmi-driver /usr/local/bin/ && rm -rf target ~/.cargo/registry
