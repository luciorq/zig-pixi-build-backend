const std = @import("std");
const builtin = @import("builtin");

// From libadd.a, which build.zig makes with the exported $CC and $AR.
extern fn add(a: c_int, b: c_int) c_int;

pub fn main() void {
    std.debug.print("ar-zig: add(2, 3) = {d} on {s}-{s}\n", .{
        add(2, 3),
        @tagName(builtin.target.cpu.arch),
        @tagName(builtin.target.os.tag),
    });
}
