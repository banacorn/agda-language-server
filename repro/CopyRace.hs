module Main (main) where
import Control.Concurrent
import Control.Exception (IOException, bracket, try)
import Control.Monad
import qualified Data.ByteString as BS
import System.Directory
import System.FilePath
import System.IO
import System.IO.Error (isAlreadyInUseError)

copyTree :: FilePath -> FilePath -> IO ()
copyTree from to = do
  createDirectoryIfMissing True to
  entries <- listDirectory from
  forM_ entries $ \entry -> do
    let source = from </> entry
        dest = to </> entry
    directory <- doesDirectoryExist source
    if directory then copyTree source dest
      else BS.readFile source >>= BS.writeFile dest
main :: IO ()
main = bracket create removeDirectoryRecursive $ \dir -> do
  let source = "test/data/HoverLibrary/hover-library.agda-lib"
      dest = dir </> "copy"
  withBinaryFile source ReadMode $ \_ -> do
    old <- try (copyFile source dest) :: IO (Either IOException ())
    case old of
      Left err | isAlreadyInUseError err -> putStrLn "Old copyFile source-lock failure reproduced"
      _ -> error ("Expected Windows source lock: " ++ show old)
    BS.readFile source >>= BS.writeFile dest
    original <- BS.readFile source
    copied <- BS.readFile dest
    unless (original == copied) (error "Copied content differs")
    putStrLn "Current ByteString copy passes with the same reader"
  forM_ ["Hover", "HoverLibrary"] $ \fixture -> do
    forM_ [1..100 :: Int] $ \_ -> do
      start <- newEmptyMVar
      completions <- forM [1..32 :: Int] $ \worker -> do
        done <- newEmptyMVar
        _ <- forkIO $ do
          readMVar start
          result <- try (copyTree ("test/data" </> fixture) (dir </> fixture </> show worker)) :: IO (Either IOException ())
          putMVar done result
        return done
      putMVar start ()
      results <- mapM takeMVar completions
      forM_ results $ either (error . show) return
    putStrLn (fixture ++ ": 3200 concurrent fixture copies passed")
  where
    create = do
      temp <- getTemporaryDirectory
      (path, handle) <- openBinaryTempFile temp "als-copy-verification"
      hClose handle
      removeFile path
      createDirectory path
      return path
