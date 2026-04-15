# KillExporter Plugin — Full Source Code

Save these 3 files to `ExileApi2/Plugins/Source/KillExporter/` to recompile.

## KillExporter.csproj
```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0-windows</TargetFramework>
    <OutputType>Library</OutputType>
    <UseWindowsForms>true</UseWindowsForms>
    <PlatformTarget>x64</PlatformTarget>
    <LangVersion>latest</LangVersion>
    <DebugType>embedded</DebugType>
  </PropertyGroup>
  <ItemGroup>
    <Reference Include="ExileCore">
      <HintPath>$(exapiPackage)\ExileCore.dll</HintPath>
      <Private>False</Private>
    </Reference>
    <Reference Include="GameOffsets">
      <HintPath>$(exapiPackage)\GameOffsets.dll</HintPath>
      <Private>False</Private>
    </Reference>
  </ItemGroup>
  <ItemGroup>
    <PackageReference Include="ImGui.NET" Version="1.90.0.1" />
    <PackageReference Include="Newtonsoft.Json" Version="13.0.3" />
    <PackageReference Include="SharpDX.Mathematics" Version="4.2.0" />
  </ItemGroup>
</Project>
```

## KillExporterSettings.cs
```csharp
using ExileCore.Shared.Interfaces;
using ExileCore.Shared.Nodes;

namespace KillExporter;

public class KillExporterSettings : ISettings
{
    public ToggleNode Enable { get; set; } = new ToggleNode(true);
    public TextNode OutputPath { get; set; } = new TextNode("");
    public RangeNode<int> WriteIntervalMs { get; set; } = new RangeNode<int>(1000, 500, 5000);
}
```

## KillExporter.cs
See the compiled DLL in `ExileApi2/Plugins/Compiled/KillExporter/KillExporter.dll`
The full source was the last version compiled — features:
- Tracks all monster deaths via entity.IsDead
- Gets rarity from ObjectMagicProperties.Rarity (MonsterRarity enum)
- Gets name from Render component or entity.Path
- Tracks fight start when rare/unique HP drops below max
- Logs fight duration on death
- Outputs: kills by type, kills by rarity, notable kills with full stats, active fights, debug rarity log
- Writes to exileapi_data.json every 1 second

## How to Compile
```bat
set PATH=C:\Program Files\dotnet;%PATH%
set exapiPackage=path\to\ExileApi2
cd Plugins\Source\KillExporter
dotnet build -c Release -o ..\..\Compiled\KillExporter
```
Then delete Source/KillExporter folder to prevent ExileApi recompilation conflicts.
