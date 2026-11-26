# Validation image: the ngiab-bmidriver-fork:24bd5b8 image with bmi-driver rebuilt from the
# greenspacedev fork's f64-output branch (adds the lossless output_format = "f64").
# Built FROM the 24bd5b8 image, not awiciroh/ngiab:latest, so the model libraries
# (/dmod/shared_libs) are byte-identical to the ones calibration runs used.
# Build with rust/validation/build_image.sh <bmi-driver commit> (context = git archive of it).
FROM ngiab-bmidriver-fork:24bd5b8
COPY src-tree/ /opt/bmi-driver-f64/
RUN cd /opt/bmi-driver-f64 && cargo build --release --locked \
 && cp target/release/bmi-driver /usr/local/bin/bmi-driver \
 && cp VERSION /opt/bmi-driver/VERSION \
 && rm -rf target ~/.cargo/registry
