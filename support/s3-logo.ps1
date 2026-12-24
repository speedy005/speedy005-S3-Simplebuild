$ErrorActionPreference = 'Stop'
try {
    Add-Type -AssemblyName PresentationFramework
    $path = [IO.Path]::Combine([Environment]::CurrentDirectory, 'speedy_s3.png')
    $bitmap = [Windows.Media.Imaging.BitmapImage]::new()
    $bitmap.BeginInit()
    $bitmap.CacheOption = 'OnLoad'
    $bitmap.UriSource = [Uri]::new($path)
    $bitmap.EndInit()

    if (-not $S3MarginOnly) {
        $image = [Windows.Controls.Image]::new()
        [Windows.Media.RenderOptions]::SetBitmapScalingMode($image, 'HighQuality')
        $image.Source = $bitmap
        $image.Stretch = 'Uniform'
        $window = [Windows.Window]::new()
        $window.WindowStyle = 'None'
        $window.ResizeMode = 'NoResize'
        $window.AllowsTransparency = $true
        $window.Background = [Windows.Media.Brushes]::Transparent
        $window.ShowInTaskbar = $false
        $window.ShowActivated = $false
        $window.Topmost = $true
        $window.WindowStartupLocation = 'CenterScreen'
        $area = [Windows.SystemParameters]::WorkArea
        $window.Width = $window.Height = [Math]::Min(800.0, 0.75 * [Math]::Min($area.Width, $area.Height))
        $window.Content = $image
        $timer = [Windows.Threading.DispatcherTimer]::new()
        $timer.Interval = [TimeSpan]::FromSeconds(2)
        $timer.Add_Tick({ $timer.Stop(); $window.Close() })
        $window.Add_ContentRendered({ $timer.Start() })
        [void]$window.ShowDialog()
    }

    # Pre-scale the original for the terminal margin. No files are created.
    foreach ($n in 8,10,12,16,20,24,28,32,36,40,44,48,56,64) {
        $scaled = [Windows.Media.Imaging.TransformedBitmap]::new($bitmap,
            [Windows.Media.ScaleTransform]::new($n / $bitmap.PixelWidth, $n / $bitmap.PixelHeight))
        $rgb = [Windows.Media.Imaging.FormatConvertedBitmap]::new($scaled,
            [Windows.Media.PixelFormats]::Bgra32, $null, 0)
        $pixels = [byte[]]::new($n * $n * 4)
        $rgb.CopyPixels($pixels, $n * 4, 0)
        [Console]::WriteLine(('{0}:{1}' -f $n, [BitConverter]::ToString($pixels).Replace('-', '')))
    }
    # Transparent sixel for Windows Terminal. Prepare it once, outside dialog.
    if ($S3Size -gt 0) {
        try {
            $n = [int]$S3Size
            $scaled = [Windows.Media.Imaging.TransformedBitmap]::new($bitmap,
                [Windows.Media.ScaleTransform]::new($n / $bitmap.PixelWidth, $n / $bitmap.PixelHeight))
            $rgba = [Windows.Media.Imaging.FormatConvertedBitmap]::new($scaled,
                [Windows.Media.PixelFormats]::Bgra32, $null, 0)
            $pixels = [byte[]]::new($n * $n * 4)
            $rgba.CopyPixels($pixels, $n * 4, 0)
            $out = [Text.StringBuilder]::new()
            [void]$out.Append(('"{0};1;{1};{1}' -f 1,$n))
            $palette = @{}
            for ($y=0; $y -lt $n; $y+=6) {
                $bands = @{}
                for ($dy=0; $dy -lt 6 -and $dy+$y -lt $n; $dy++) {
                    $i = ($y+$dy)*$n*4
                    for ($x=0; $x -lt $n; $x++) {
                        if ($pixels[$i+3] -ge 96) {
                            $r = [int]($pixels[$i+2]/51)
                            $g = [int]($pixels[$i+1]/51)
                            $b = [int]($pixels[$i]/51)
                            $key = $r*36+$g*6+$b
                            if (!$palette.ContainsKey($key)) {
                                $palette[$key] = $true
                                [void]$out.Append(('#{0};2;{1};{2};{3}' -f $key,($r*20),($g*20),($b*20)))
                            }
                            if (!$bands.ContainsKey($key)) { $bands[$key] = [byte[]]::new($n) }
                            $bands[$key][$x] += 1 -shl $dy
                        }
                        $i+=4
                    }
                }
                if ($y) { [void]$out.Append('-') }
                foreach ($key in $bands.Keys) {
                    $line = $bands[$key]
                    [void]$out.Append(('$#{0}' -f $key))
                    for ($x=0; $x -lt $n; $x++) {
                        $start = $x
                        while ($x+1 -lt $n -and $line[$x+1] -eq $line[$start]) { $x++ }
                        $count = $x-$start+1
                        if ($line[$x] -eq 0 -and $x+1 -eq $n) { break }
                        $ch = [char](63+$line[$x])
                        if ($count -gt 3) { [void]$out.Append(('!{0}{1}' -f $count,$ch)) }
                        else { [void]$out.Append($ch,$count) }
                    }
                }
            }
            [Console]::WriteLine('SIXEL:' + $out.ToString())
        } catch { } # Keep the text preview on conversion failure.
    }
} catch { exit 1 }
