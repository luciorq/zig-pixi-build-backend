const std = @import("std");

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    const optimize = b.standardOptimizeOption(.{});

    // A foreign sub-build in miniature: compile with $CC and archive with
    // $AR/$RANLIB from the environment, as make, cmake or autotools would.
    // The backend exports these for the target (zig cc with the target
    // triple; zig ar, or llvm-ar on a mac build machine for non-mac
    // targets, because Apple's ar cannot index ELF/COFF members).
    //
    // The tools and the target go in as arguments, read at configure time:
    // zig caches a system command by its arguments, not its environment,
    // so a $CC read inside the script would let a build for one target
    // reuse the archive made for another.
    const env = b.graph.environ_map;
    const archive = b.addSystemCommand(&.{
        "sh", "-c",
        \\set -e
        \\cc=$1 ar=$2 ranlib=$3 src=$5 out=$6
        \\$cc -c "$src" -o "$out.o"
        \\rm -f "$out"
        \\$ar rc "$out" "$out.o"
        \\$ranlib "$out"
        ,
        "sh",
        env.get("CC") orelse "cc",
        env.get("AR") orelse "ar",
        env.get("RANLIB") orelse "ranlib",
        target.result.zigTriple(b.allocator) catch @panic("OOM"),
    });
    archive.addFileArg(b.path("src/add.c"));
    const libadd = archive.addOutputFileArg("libadd.a");

    const mod = b.createModule(.{
        .root_source_file = b.path("src/main.zig"),
        .target = target,
        .optimize = optimize,
        .link_libc = true,
    });
    mod.addObjectFile(libadd);

    const exe = b.addExecutable(.{ .name = "ar-zig", .root_module = mod });
    b.installArtifact(exe);
}
