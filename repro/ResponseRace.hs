module Main (main) where
import Control.Concurrent
import Control.Monad (unless)
import Server.ResponseController
import System.Environment (getArgs)
import System.Exit (exitFailure)
import System.Timeout (timeout)
main :: IO ()
main = do
  args <- getArgs
  let expectRace = args == ["old"]
      limit = if expectRace then 200000 else 1000000
      go i | i >= limit = return False
           | otherwise = do
              c <- new
              done <- dispatch c
              finished <- newEmptyMVar
              waiter <- forkIO (setCheckpointAndWait c >> putMVar finished ())
              case i `mod` 3 of
                0 -> return ()
                1 -> yield
                _ -> threadDelay 1
              done ()
              result <- timeout 1000000 (takeMVar finished)
              case result of
                Just () -> go (i + 1)
                Nothing -> do
                  killThread waiter
                  putStrLn ("Lost checkpoint at iteration " ++ show i)
                  return True
  raced <- go (0 :: Int)
  unless (raced == expectRace) exitFailure
  putStrLn (if expectRace then "Old implementation race reproduced" else "Current implementation passed 1000000 iterations")
