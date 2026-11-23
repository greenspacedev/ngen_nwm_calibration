# awiciroh/ngiab plus valgrind (callgrind) for function-level profiling without root/perf access.
# Build: docker build -t ngiab-prof:local profiling/
FROM awiciroh/ngiab:latest
RUN dnf install -y valgrind && dnf clean all
