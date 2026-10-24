using System;
using System.Collections.Generic;
using System.Numerics;

namespace Relicable.Data;

// Authored ground approach routes for targets that sit behind a cave/level transition.
//
// The authored MonsterNoteTarget coordinate is only a representative point: the server does not
// send the mob (and its real position) until the player gets close. These routes are player-walked
// ground paths that bring the character into that detection range. They are used as a one-shot
// vnavmesh Path.MoveTo list (fly=false); they are not pathfind results and must remain safe,
// walkable polylines. Add more points here if a segment clips geometry.
public static class ApproachAreas
{
    public sealed record Area(
        uint Territory,
        Vector3 CenterWorld,
        float Radius,
        IReadOnlyList<Vector3> Path);

    // U'Ghamaro Mines, Outer La Noscea. The broad disc matches the existing no-fly footprint; the
    // path itself is the ground route captured while entering the cave.
    private static readonly Area[] Areas =
    {
        new(
            Territory: 180,
            CenterWorld: new Vector3(51f, 0f, -699f),
            Radius: 220f,
            Path: new[]
            {
                new Vector3(70.767356872559f, 55.549869537354f, -515.07763671875f),
                new Vector3(75.306083679199f, 53.005912780762f, -540.21246337891f),
                new Vector3(81.28052520752f, 39.90518951416f, -573.54010009766f),
            }),
    };

    // Returns a copy of the ground approach path when the target's authored point falls inside an
    // authored area, or null when the target needs no special approach.
    public static List<Vector3>? PathFor(uint territory, Vector3? position)
    {
        if (position is not { } p)
            return null;

        foreach (var area in Areas)
        {
            if (area.Territory != territory)
                continue;
            var dx = p.X - area.CenterWorld.X;
            var dz = p.Z - area.CenterWorld.Z;
            if (dx * dx + dz * dz > area.Radius * area.Radius)
                continue;
            return new List<Vector3>(area.Path);
        }
        return null;
    }
}
