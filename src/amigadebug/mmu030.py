#A 68030's table walk in Python, for the tables a kick builds: what a logical address becomes under a TC and a root, as the CPU's own search finds it.
def walk(read, tc, root, addr):
    #read(address) answers the longword there. Short descriptors only, as the kick writes. Answers (physical, write protected), or None where a descriptor is invalid.
    used = (tc >> 16) & 15
    (table, protected) = (root, False)
    for width in ((tc >> 12) & 15, (tc >> 8) & 15, (tc >> 4) & 15, tc & 15):
        if not width:
            break
        used += width
        shift = 32 - used
        desc = read(table + 4 * ((addr >> shift) & ((1 << width) - 1)))
        protected |= bool(desc & 4)
        if desc & 3 == 0:
            return None
        #A page descriptor, early terminating or at the last level: its address, and below it whatever of the logical address no level has used.
        if desc & 3 == 1:
            low = (1 << shift) - 1
            return (((desc & 0xFFFFFF00) & ~low) | (addr & low), protected)
        table = desc & 0xFFFFFFF0
    return None
