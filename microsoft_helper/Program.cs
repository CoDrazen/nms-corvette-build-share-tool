// SPDX-License-Identifier: GPL-3.0-only
using System.Text;
using System.Text.Json;
using libNOM.io;
using libNOM.io.Enums;
using libNOM.io.Settings;
using Newtonsoft.Json.Linq;

// The writer only accepts a private staging copy; live updates are performed
// by the Python transaction layer after backup and validation.
Console.InputEncoding = new UTF8Encoding(false);
Console.OutputEncoding = new UTF8Encoding(false);

if (args.Length < 2 || !new[] { "list", "read", "describe", "write-restore" }.Contains(args[0]))
{
    Console.Error.WriteLine("Usage: list <wgs> | read|describe <wgs> <index> | write-restore <wgs> <index> <restore-base-index>");
    return 2;
}

try
{
    string folder = Path.GetFullPath(args[1]);
    if (!File.Exists(Path.Combine(folder, "containers.index")))
        throw new InvalidOperationException("The selected WGS index is missing.");

    var settings = new PlatformSettings
    {
        LoadingStrategy = LoadingStrategyEnum.Hollow,
        UseMapping = true,
        UseExternalSourcesForUserIdentification = false,
        Watcher = false,
    };
    var platform = new PlatformMicrosoft(folder, settings);
    var saves = platform.GetSaveContainers().Where(item => item.Exists).ToList();
    if (args[0] == "list" && args.Length == 2)
    {
        Console.WriteLine(JsonSerializer.Serialize(saves.Select(item => new
        {
            collection_index = item.CollectionIndex,
            slot = item.SlotIndex + 1,
            kind = item.CollectionIndex % 2 == 0 ? "auto" : "manual",
            compatible = item.IsCompatible,
        }).OrderBy(item => item.collection_index)));
        return 0;
    }
    if (args.Length < 3 || !int.TryParse(args[2], out int index) || index < 0)
        throw new InvalidOperationException("A valid collection index is required.");
    var save = saves.SingleOrDefault(item => item.CollectionIndex == index);
    if (save is null || !save.IsCompatible)
        throw new InvalidOperationException("The requested save is missing or incompatible.");

    if (args[0] == "describe" && args.Length == 3)
    {
        string RelativeFile(FileInfo? file)
        {
            if (file is null || !file.Exists)
                throw new InvalidOperationException("A WGS payload is missing.");
            string relative = Path.GetRelativePath(folder, file.FullName);
            if (Path.IsPathRooted(relative) || relative == ".." ||
                relative.StartsWith(".." + Path.DirectorySeparatorChar, StringComparison.Ordinal))
                throw new InvalidOperationException("A WGS payload is outside its container.");
            return relative;
        }
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            collection_index = save.CollectionIndex,
            data = RelativeFile(save.DataFile),
            meta = RelativeFile(save.MetaFile),
        }));
        return 0;
    }
    platform.Load(save);
    if (!save.IsLoaded || !save.IsCompatible)
        throw new InvalidOperationException("The requested save could not be loaded safely.");
    if (args[0] == "read" && args.Length == 3)
    {
        Console.WriteLine(save.GetJsonObject().ToString(Newtonsoft.Json.Formatting.None));
        return 0;
    }
    if (args[0] != "write-restore" || args.Length != 4 ||
        !int.TryParse(args[3], out int baseIndex) || baseIndex < 0)
        throw new InvalidOperationException("Invalid write arguments.");

    // Staging layout: <private-stage>/wgs/<account>/containers.index.
    var account = new DirectoryInfo(folder);
    var wgs = account.Parent;
    var stage = wgs?.Parent;
    if (wgs is null || stage is null || wgs.Name != "wgs" ||
        !File.Exists(Path.Combine(stage.FullName, ".nms-microsoft-staging")))
        throw new InvalidOperationException("Writes are restricted to a marked staging copy.");
    if ((File.GetAttributes(Path.Combine(stage.FullName, ".nms-microsoft-staging")) & FileAttributes.ReparsePoint) != 0)
        throw new InvalidOperationException("A linked staging marker is not allowed.");
    for (DirectoryInfo? current = account; current is not null; current = current.Parent)
    {
        if ((current.Attributes & FileAttributes.ReparsePoint) != 0)
            throw new InvalidOperationException("Linked staging paths are not allowed.");
    }
    var pending = new Stack<string>();
    pending.Push(folder);
    while (pending.Count > 0)
    {
        foreach (string path in Directory.EnumerateFileSystemEntries(pending.Pop()))
        {
            var attributes = File.GetAttributes(path);
            if ((attributes & FileAttributes.ReparsePoint) != 0)
                throw new InvalidOperationException("Linked staging entries are not allowed.");
            if ((attributes & FileAttributes.Directory) != 0)
                pending.Push(path);
        }
    }
    var incoming = JObject.Parse(Console.In.ReadToEnd());
    var sourceBase = incoming.SelectToken($"BaseContext.PlayerStateData.PersistentPlayerBases[{baseIndex}]");
    if (sourceBase?["BaseType"]?["PersistentBaseTypes"]?.Value<string>() != "PlayerShipBase" ||
        sourceBase["Objects"] is not JArray objects || objects.Any(item => item.Type != JTokenType.Object))
        throw new InvalidOperationException("The staged restore point does not contain the expected Corvette build.");
    var root = save.GetJsonObject();
    root.RemoveAll();
    foreach (var property in incoming.Properties())
        root.Add(property.Name, property.Value.DeepClone());
    save.IsSynced = false;
    platform.Write(save);
    Console.WriteLine("Staged save written.");
    return 0;
}
catch (Exception ex)
{
    Console.Error.WriteLine($"Microsoft save helper failed ({ex.GetType().Name}): {ex.Message}");
    return 1;
}
