"""Resilience integration tests for fallback paths and error handling."""

import importlib
import stat
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, mock_open, patch

import pytest

# NOTE: No top-level import of auto_deinterlancer to ensure coverage starts first.
# We use the 'ad' fixture from conftest.py instead.


def test_process_video_av1_mode(ad):
    """Test the AV1 encoder branch (intermediate exists path)."""
    mock_stat = MagicMock()
    mock_stat.st_size = 5000

    with patch("auto_deinterlancer.ENCODER", "av1"):
        input_p = Path("av1_test.mp4")

        with patch.object(Path, "exists") as mock_exists:
            with patch.object(Path, "stat", return_value=mock_stat):
                # Output doesn't exist, but intermediate DOES exist
                mock_exists.side_effect = [False, True, True, True, True]

                with patch("auto_deinterlancer.get_duration", return_value=10.0):
                    with patch("auto_deinterlancer.get_start_time", return_value=0.0):
                        with patch("auto_deinterlancer.cleanup_temp_files"):
                            with patch("auto_deinterlancer.shutil.which", return_value="/bin/tool"):
                                with patch("auto_deinterlancer.HW_SETTINGS", {"use_gpu_opencl": False, "cpu_threads": 4}):
                                    with (
                                        patch("auto_deinterlancer.log_info"),
                                        patch("auto_deinterlancer.log_debug"),
                                        patch("auto_deinterlancer.log_error"),
                                    ):
                                        # Intermediate exists, so code skips to cleanup
                                        ad.process_video(input_p)


@pytest.mark.usefixtures("stub_source_digest")
def test_process_video_sync_trim(ad):
    """Test the audio trimming branch."""
    mock_stat = MagicMock()
    mock_stat.st_size = 5000

    with patch("modules.runtime.pipeline.AUDIO_OFFSET", -5.0):
        input_p = Path("trim_test.mp4")
        with patch.object(Path, "exists") as mock_exists:
            with patch.object(Path, "stat", return_value=mock_stat):
                mock_stat.st_mode = stat.S_IFREG
                mock_exists.side_effect = [True, False, False, False, False]

                with patch("modules.runtime.pipeline.get_duration", return_value=10.0):
                    with patch("modules.runtime.pipeline.cleanup_temp_files"):
                        with patch("modules.runtime.pipeline.shutil.which", return_value="/bin/tool"):
                            with patch("modules.runtime.pipeline.get_vpy_info", return_value=(1000, 30.0, 720, 576, "YUV420P10")):
                                with patch("modules.runtime.pipeline._run_encoding_pipeline", return_value=True) as mock_run:
                                    with patch("modules.runtime.pipeline.AUDIO_CODEC", "aac"):
                                        with patch("modules.runtime.pipeline.AUDIO_BITRATE", "320k"):
                                            with patch("os.path.exists", return_value=True):
                                                with (
                                                    patch("modules.runtime.pipeline.log_info"),
                                                    patch("modules.runtime.pipeline.log_debug"),
                                                    patch("modules.runtime.pipeline.log_error"),
                                                ):
                                                    with patch("modules.runtime.pipeline.update_progress"):
                                                        ad.process_video(input_p)
                                                        assert mock_run.called


@pytest.mark.usefixtures("stub_source_digest")
def test_intermediate_failure(ad):
    """Test Intermediate encoding failed."""
    input_p = Path("fail_test.mp4")

    mock_stat = MagicMock()
    mock_stat.st_size = 5000

    with patch.object(Path, "exists") as mock_exists:
        mock_exists.side_effect = [True, False, False, False, False]
        with patch.object(Path, "stat", return_value=mock_stat):
            mock_stat.st_mode = stat.S_IFREG
            with patch("modules.runtime.pipeline.create_vpy_script"):
                with patch("auto_deinterlancer.shutil.which", return_value="/bin/tool"):
                    with patch("auto_deinterlancer.log_info"), patch("auto_deinterlancer.log_debug"):
                        with patch("os.path.exists", return_value=True):
                            with patch("modules.runtime.pipeline.get_duration", return_value=10.0):
                                with patch("modules.runtime.pipeline.get_vpy_info", return_value=(1000, 30.0, 720, 576, "YUV420P10")):
                                    with patch("modules.runtime.pipeline._run_encoding_pipeline", return_value=False) as mock_run:
                                        with patch("auto_deinterlancer.update_progress"):
                                            ad.process_video(input_p)
                                            assert mock_run.called


def test_process_video_av1_cpu_mode(ad):
    """Test AV1 CPU path (intermediate exists path)."""
    mock_stat = MagicMock()
    mock_stat.st_size = 5000

    input_p = Path("av1_cpu.mp4")
    with (
        patch("auto_deinterlancer.HW_SETTINGS", {"use_gpu_opencl": False, "cpu_threads": 4}),
        patch("auto_deinterlancer.ENCODER", "av1"),
        patch.object(Path, "exists") as mock_exists,
        patch.object(Path, "stat", return_value=mock_stat),
        patch("auto_deinterlancer.get_duration", return_value=10.0),
        patch("auto_deinterlancer.get_start_time", return_value=0.0),
        patch("auto_deinterlancer.cleanup_temp_files"),
        patch("auto_deinterlancer.shutil.which", return_value="/bin/tool"),
        patch("auto_deinterlancer.log_info"),
        patch("auto_deinterlancer.log_debug"),
        patch("auto_deinterlancer.log_error"),
    ):
        mock_exists.side_effect = [False, True, True, True, True]
        ad.process_video(input_p)


def test_main_no_files(ad):
    """Test main when no files selected."""
    with patch("builtins.input", return_value=""):
        # Patch check_requirements to avoid exit on missing tools
        with patch("modules.runtime.pipeline.check_requirements"):
            # Patch get_input_files to return empty
            with patch("modules.runtime.pipeline.get_input_files", return_value=[]):
                with patch("sys.argv", ["script.py"]):
                    with patch("modules.runtime.pipeline.log_info"):
                        ad.main()
                        # If input prompt shown, it passed


def test_get_cpu_name_fallback_win(ad):
    """Registry lookup failure falls through to platform.processor()."""
    # Fully mocked, so this runs on every platform: the POSIX probe is silenced
    # so the Windows branch is the only thing under test.
    with patch("winreg.OpenKey", side_effect=OSError):
        with patch("modules.core.utils._get_posix_cpu_name", return_value=None):
            with patch("platform.processor", return_value="FallbackCPU"):
                assert ad.get_cpu_name() == "FallbackCPU"


def test_get_cpu_name_fallback_linux(ad):
    """Linux /proc lookup failure falls through to platform.processor()."""
    # Fully mocked, so this runs on every platform.
    with patch("modules.core.utils.winreg", None):
        with patch("modules.core.utils._get_linux_cpu_name", return_value=None):
            with patch("platform.system", return_value="Linux"):
                with patch("platform.processor", return_value="FallbackCPU"):
                    assert ad.get_cpu_name() == "FallbackCPU"


def test_cleanup_logic(ad):
    """Test cleanup_temp_files loop."""
    work_dir = MagicMock()
    f1 = MagicMock()
    f1.is_file.return_value = True
    f1.name = "test_temp_script.vpy"
    f2 = MagicMock()
    f2.is_file.return_value = True
    f2.name = "test.ffindex"

    work_dir.glob.side_effect = [[f1], [f2], [], [], [], []]

    ad.cleanup_temp_files(work_dir, "test")
    assert f1.unlink.called
    assert f2.unlink.called


def test_get_gpu_name_fallback(ad):
    """Test GPU detection failure."""
    with patch("subprocess.check_output", side_effect=OSError):
        assert ad.get_gpu_name() == "Generic / Not Detected"


def test_get_duration_fallback(ad):
    """Test duration logic."""
    with patch("subprocess.check_output") as mock_run:
        mock_run.side_effect = [b"N/A", b"123.45"]
        dur = ad.get_duration("file.mp4")
        assert dur == 123.45


def test_get_fps_float(ad):
    """Test direct float FPS."""
    with patch("subprocess.check_output") as mock_run:
        mock_run.return_value = b"24.0"
        assert ad.get_fps("f.mp4") == 24.0


def testget_input_files_cli_dir(ad):
    """Test CLI directory scanning."""
    with patch("sys.argv", ["script.py", "test_dir"]):
        with patch("auto_deinterlancer.Path.is_dir", return_value=True):
            with patch("auto_deinterlancer.Path.is_file", return_value=False):
                with patch("auto_deinterlancer.Path.iterdir") as mock_iter:
                    f = MagicMock()
                    f.is_file.return_value = True
                    f.suffix = ".mp4"
                    f.name = "v.mp4"
                    mock_iter.return_value = [f]
                    files = ad.get_input_files()
                    assert len(files) == 1


def testget_input_files_single_quote(ad, tmp_path):
    """Test single quote cleanup."""
    video = tmp_path / "video.mp4"
    video.touch()
    with patch("builtins.input", return_value=f"'{video}'"), patch("sys.argv", ["script.py"]):
        assert ad.get_input_files() == [video]


def testget_input_files_several_dropped_and_one_missing(ad, tmp_path):
    """Every file of one drop is taken, and one that is not there is named."""
    videos = [tmp_path / "tape one.mp4", tmp_path / "tape two.mkv"]
    for video in videos:
        video.touch()
    dropped = " ".join(f'"{path}"' for path in [*videos, tmp_path / "gone.mp4"])
    with patch("builtins.input", return_value=dropped), patch("sys.argv", ["script.py"]):
        with patch("modules.runtime.inputs.log_error") as said:
            assert ad.get_input_files() == videos
    assert "gone.mp4" in said.call_args.args[0]


def testget_input_files_no_default(ad):
    """Test return empty."""
    with patch("builtins.input", return_value=""):
        with patch("auto_deinterlancer.Path.exists", return_value=False):
            with patch("sys.argv", ["script.py"]):
                files = ad.get_input_files()
                assert files == []


def testget_input_files_eof(ad):
    """EOF at the interactive prompt exits cleanly without input files."""
    with patch("builtins.input", side_effect=EOFError):
        with patch("sys.argv", ["script.py"]):
            assert ad.get_input_files() == []


def test_check_requirements_missing_tools(ad):
    """Test check_requirements when tools are missing."""
    with patch("shutil.which", side_effect=lambda x: None if x == "ffmpeg" else "/bin/" + x):
        with patch("modules.core.utils.log_error") as mock_log:
            with patch("sys.exit") as mock_exit:
                ad.check_requirements()
                assert mock_exit.called
                assert mock_log.called


def test_check_requirements_success(ad):
    """Test check_requirements success."""
    with patch("shutil.which", return_value="/bin/tool"):
        with patch("sys.exit") as mock_exit:
            ad.check_requirements()
            assert not mock_exit.called


def test_detect_hardware_settings_windows_path(ad):
    """Test hardware detection Windows path via ctypes mock."""
    mock_ctypes = MagicMock()

    mock_ctypes.Structure = type("_MockStructure", (), {"_fields_": []})

    for attr_name in ("c_ulong", "c_ulonglong"):
        setattr(mock_ctypes, attr_name, int)
    mock_ctypes.sizeof.return_value = 128
    mock_ctypes.byref.side_effect = str

    mock_kernel32 = MagicMock()
    mock_ctypes.windll.kernel32 = mock_kernel32

    with patch.dict(sys.modules, {"ctypes": mock_ctypes}):
        ad.detect_hardware_settings()


def test_get_cpu_name_windows_success(ad):
    """Test CPU name Windows registry path success."""
    # Depends on winreg being available (mocked in conftest)
    with patch("winreg.OpenKey"):
        with patch("winreg.QueryValueEx", return_value=["Intel Mock CPU", 0]):
            name = ad.get_cpu_name()
            assert name == "Intel Mock CPU"


def test_module_reload_coverage(ad):
    """Reload module to capture top-level statements coverage."""
    importlib.reload(ad)


def test_setup_environment_paths(ad):
    """Test setup_environment with existent paths to cover lines 61-72."""

    def _exists_paths(path):
        path_text = str(path).replace("\\", "/")
        if path_text.endswith("/.venv"):
            return False
        if path_text.endswith("/vs/plugins"):
            return False
        if path_text.endswith("/vs/vs-plugins"):
            return True
        return True

    with patch("os.path.exists", side_effect=_exists_paths):
        with patch("os.environ", {"PATH": "/usr/bin"}):
            with patch("auto_deinterlancer.log_debug"):
                ad.setup_environment()


def test_setup_environment_vapoursynth_plugins(ad):
    """Test setup_environment with VapourSynth plugin path existing."""
    with patch("os.path.exists", return_value=True):
        with patch.dict("os.environ", {"PATH": "/usr/bin"}):
            with patch("auto_deinterlancer.log_debug"):
                ad.setup_environment()


def test_create_vpy_auto_fps_pal(ad):
    """Test VPY creation with auto FPS detection detecting PAL (25fps)."""
    with patch("auto_deinterlancer.TV_STANDARD", "auto"):
        with patch("modules.runtime.vspipe.get_fps", return_value=25.0):
            with patch("auto_deinterlancer.HW_SETTINGS", {"cpu_threads": 4, "ram_cache_mb": 4000, "use_gpu_opencl": False}):
                with patch("builtins.open", mock_open()) as m_open:
                    with patch("os.path.exists", return_value=False):
                        with patch("os.path.getsize", return_value=100):
                            with patch("auto_deinterlancer.log_debug"):
                                ad.create_vpy_script("/in.mp4", "/out.vpy", "QTGMC")
                                # Verify PAL fps values in written content
                                written_content = "".join(
                                    call[0][0].decode() if isinstance(call[0][0], bytes) else call[0][0]
                                    for call in m_open().write.call_args_list
                                )
                                assert "fpsnum=25" in written_content


def test_create_vpy_auto_fps_ntsc(ad):
    """Test VPY creation with auto FPS detection detecting NTSC (29.97fps)."""
    with patch("auto_deinterlancer.TV_STANDARD", "auto"):
        with patch("modules.runtime.vspipe.get_fps", return_value=29.97):
            with patch("auto_deinterlancer.HW_SETTINGS", {"cpu_threads": 4, "ram_cache_mb": 4000, "use_gpu_opencl": False}):
                with patch("builtins.open", mock_open()):
                    with patch("os.path.exists", return_value=False):
                        with patch("os.path.getsize", return_value=100):
                            with patch("auto_deinterlancer.log_debug"):
                                ad.create_vpy_script("/in.mp4", "/out.vpy", "QTGMC")


def test_create_vpy_mvsfunc_path_exists(ad):
    """Test VPY creation with mvsfunc path existing (line 244)."""

    def exists_side_effect(path):
        if "mvsfunc" in str(path):
            return True
        return False

    with patch("auto_deinterlancer.HW_SETTINGS", {"cpu_threads": 4, "ram_cache_mb": 4000, "use_gpu_opencl": False}):
        with patch("builtins.open", mock_open()):
            with patch("os.path.exists", side_effect=exists_side_effect):
                with patch("os.path.getsize", return_value=100):
                    with patch("auto_deinterlancer.log_debug"):
                        ad.create_vpy_script("/in.mp4", "/out.vpy", "QTGMC")


def test_create_vpy_plugin_exists(ad):
    """Test VPY creation with plugin files existing (line 263)."""

    def exists_side_effect(path):
        if "vs-plugins" in str(path) and ".dll" in str(path):
            return True
        return False

    with patch("auto_deinterlancer.HW_SETTINGS", {"cpu_threads": 4, "ram_cache_mb": 4000, "use_gpu_opencl": False}):
        with patch("builtins.open", mock_open()):
            with patch("os.path.exists", side_effect=exists_side_effect):
                with patch("os.path.getsize", return_value=100):
                    with patch("auto_deinterlancer.log_debug"):
                        ad.create_vpy_script("/in.mp4", "/out.vpy", "QTGMC")


def test_create_vpy_site_packages_in_path(ad):
    """Test VPY creation with site-packages in sys.path (line 229)."""
    with patch("auto_deinterlancer.HW_SETTINGS", {"cpu_threads": 4, "ram_cache_mb": 4000, "use_gpu_opencl": False}):
        with patch("builtins.open", mock_open()):
            with patch("os.path.exists", return_value=False):
                with patch("os.path.getsize", return_value=100):
                    with patch("sys.path", ["/path/to/venv/lib/site-packages", "/other"]):
                        with patch("auto_deinterlancer.log_debug"):
                            ad.create_vpy_script("/in.mp4", "/out.vpy", "QTGMC")


def test_get_start_time_na_value(ad):
    """Test get_start_time returning N/A (line 520)."""
    with patch("subprocess.check_output", return_value=b"N/A"):
        result = ad.get_start_time("/test.mp4")
        assert result == 0.0


def test_get_start_time_empty_value(ad):
    """Test get_start_time returning empty string."""
    with patch("subprocess.check_output", return_value=b""):
        result = ad.get_start_time("/test.mp4")
        assert result == 0.0


def test_get_gpu_name_success(ad):
    """Test GPU name parsing success (line 427)."""
    with patch("subprocess.check_output", return_value=b"GPU 0: NVIDIA GeForce RTX 3080 (UUID: xxx)"):
        name = ad.get_gpu_name()
        assert "GeForce" in name or "RTX" in name


def test_process_video_exception_handling(ad):
    """Test exception handling in process_video (lines 867-871)."""
    # Create temp directory and fake VPY file
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "test_input.mp4"
        input_path.touch()

        # Mock to cause exception
        # Mock to cause exception
        # We need exists to be True initially, then whatever logic follows.
        # But for the exception path, we just need it to work enough to trigger the error
        # and subsequent cleanup.
        def exists_side_effect_fail(_path=None):
            return True

        with patch("auto_deinterlancer.Path.exists", side_effect=exists_side_effect_fail):
            with patch("modules.runtime.pipeline.create_vpy_script", side_effect=OSError("Test Error")):
                with patch("auto_deinterlancer.shutil.which", return_value="/bin/tool"):
                    with patch("modules.runtime.pipeline.log_error") as mock_log:
                        with patch("auto_deinterlancer.log_info"), patch("auto_deinterlancer.log_debug"):
                            with pytest.raises(OSError):
                                ad.process_video(input_path)
                            assert not mock_log.called


def test_process_video_exception_with_vpy_cleanup(ad):
    """Test exception handling with VPY file cleanup (lines 870-871)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "test_input.mp4"
        input_path.touch()

        # Create a fake VPY file
        vpy_path = Path(tmpdir) / "test_input_temp_script.vpy"
        vpy_path.touch()

        # Make exists() return True generally, but handle specific cases if needed
        def exists_side_effect(_path=None):
            # If path argument is provided (some mock calls might pass it)
            return True

        with patch("modules.runtime.pipeline.create_vpy_script", side_effect=OSError("Test Error")):
            with patch("auto_deinterlancer.shutil.which", return_value="/bin/tool"):
                with patch("auto_deinterlancer.log_error"), patch("auto_deinterlancer.log_info"), patch("auto_deinterlancer.log_debug"):
                    # Use a generous side_effect or return_value to avoid StopIteration
                    with patch("auto_deinterlancer.Path.exists", side_effect=exists_side_effect):
                        with pytest.raises(OSError):
                            ad.process_video(input_path)


def testget_input_files_folder_scanning(ad):
    """Test folder scanning branch in get_input_files."""
    with patch("sys.argv", ["script.py"]):
        with patch("builtins.input", return_value=""):
            # Default to 'input' folder exists as directory
            with patch.object(Path, "exists", return_value=True):
                with patch.object(Path, "is_dir", return_value=True):
                    with patch.object(Path, "is_file", return_value=False):
                        mock_file = MagicMock()
                        mock_file.is_file.return_value = True
                        mock_file.suffix = ".mp4"
                        mock_file.name = "test.mp4"
                        with patch.object(Path, "iterdir", return_value=[mock_file]):
                            with patch("auto_deinterlancer.log_info"):
                                files = ad.get_input_files()
                                assert any(f.name == "test.mp4" for f in files)


def testget_input_files_with_deinterlaced_filter(ad):
    """Test that _deinterlaced files are filtered out (lines 581, 583)."""
    clean_file = MagicMock(spec=Path)
    clean_file.is_file.return_value = True
    clean_file.suffix = ".mp4"
    clean_file.name = "capture.mp4"

    filtered_file = MagicMock(spec=Path)
    filtered_file.is_file.return_value = True
    filtered_file.suffix = ".mp4"
    filtered_file.name = "capture_deinterlaced.mp4"

    with patch("sys.argv", ["script.py"]):
        with patch("builtins.input", return_value=""):
            with patch("modules.runtime.pipeline.Path.exists", return_value=True):
                with patch("modules.runtime.pipeline.Path.is_dir", return_value=True):
                    with patch("modules.runtime.pipeline.Path.iterdir", return_value=[clean_file, filtered_file]):
                        files = ad.get_input_files()

    assert files == [clean_file]


def testget_input_files_cli_with_directory(ad):
    """Test CLI directory input (line 540)."""
    mock_file = MagicMock()
    mock_file.is_file.return_value = True
    mock_file.suffix = ".mkv"
    mock_file.name = "video.mkv"

    with patch("sys.argv", ["script.py", "/some/dir"]):
        with patch.object(Path, "is_file", return_value=False):
            with patch.object(Path, "is_dir", return_value=True):
                with patch.object(Path, "iterdir", return_value=[mock_file]):
                    with patch("auto_deinterlancer.log_info"):
                        files = ad.get_input_files()
                        assert len(files) >= 1


def test_detect_hardware_gpu_found_no_nvidia(ad, assume_opencl_qtgmc_available):  # pylint: disable=unused-argument
    """Test GPU detection when nvidia-smi exists but no NVIDIA in output."""
    with patch("shutil.which", return_value="/usr/bin/nvidia-smi"):
        with patch("subprocess.check_output", return_value=b"AMD Radeon"):
            with patch("auto_deinterlancer.PERF_PROFILE", "auto"):
                settings = ad.detect_hardware_settings()
                # assume_opencl_qtgmc_available pins vapoursynth_has_opencl_qtgmc() to True,
                # and _detect_gpu_settings copies that probe result into use_gpu_opencl.
                assert settings["use_gpu_opencl"] is True


def test_detect_hardware_gpu_exception(ad):
    """Test GPU detection exception path (lines 174-175)."""
    with patch("shutil.which", return_value="/usr/bin/nvidia-smi"):
        with patch("subprocess.check_output", side_effect=OSError("nvidia-smi failed")):
            with patch("auto_deinterlancer.PERF_PROFILE", "auto"):
                settings = ad.detect_hardware_settings()
                # Should continue without GPU
                assert "use_gpu_opencl" in settings
